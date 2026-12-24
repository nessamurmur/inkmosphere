import AVFoundation
import Speech

/// The only native audio path. Audio buffers go directly to an on-device
/// recognizer and are never written to disk or forwarded to a coding client.
final class OfflineSpeech: NSObject, AVSpeechSynthesizerDelegate {
    typealias Reply = (Any?, String?) -> Void
    private let recognizer = SFSpeechRecognizer(locale: Locale(identifier: "en-US"))
    private let synth = AVSpeechSynthesizer()
    private var reading: (line: AVSpeechUtterance, reply: Reply)?
    private let audio = AVAudioSession.sharedInstance()
    private var engine: AVAudioEngine?
    private var input: SFSpeechAudioBufferRecognitionRequest?
    private var task: SFSpeechRecognitionTask?
    private var waiting: Reply?
    private var finalText: String?
    private var generation = 0

    private func readbackVoice() -> AVSpeechSynthesisVoice? {
        let dialect = Locale.preferredLanguages.first { $0.hasPrefix("en-") } ?? "en-US"
        let preferred = AVSpeechSynthesisVoice(language: dialect)
        func rank(_ voice: AVSpeechSynthesisVoice) -> (Int, Int) {
            let match = voice.identifier == preferred?.identifier ? 2 : (voice.language == dialect ? 1 : 0)
            return (voice.quality.rawValue, match)
        }
        return AVSpeechSynthesisVoice.speechVoices().filter {
            ($0.language == "en" || $0.language.hasPrefix("en-")) &&
            $0.voiceTraits.isDisjoint(with: [.isPersonalVoice, .isNoveltyVoice])
        }.max { rank($0) < rank($1) }
    }

    private func stopReading() {
        let previous = reading
        reading = nil
        synth.stopSpeaking(at: .immediate)
        previous?.reply(nil, "Readback cancelled")
    }

    // WebKit's reply is the completion of this particular utterance. An
    // earlier line may finish while its replacement is already speaking.
    private func endReading(_ line: AVSpeechUtterance, ok: Bool) {
        guard let pending = reading, pending.line === line else { return }
        reading = nil
        if ok { pending.reply(true, nil) }
        else { pending.reply(nil, "Readback cancelled") }
    }

    func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, didFinish utterance: AVSpeechUtterance) {
        DispatchQueue.main.async { [weak self] in self?.endReading(utterance, ok: true) }
    }

    func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, didCancel utterance: AVSpeechUtterance) {
        DispatchQueue.main.async { [weak self] in self?.endReading(utterance, ok: false) }
    }

    func receive(_ body: Any, _ reply: @escaping Reply) {
        if let data = body as? [String: String], let text = data["read"], !text.isEmpty, text.count <= 4000 {
            stopReading()
            guard let voice = readbackVoice() else {
                reply(nil, "No offline English voice")
                return
            }
            let line = AVSpeechUtterance(string: text)
            line.voice = voice
            synth.delegate = self
            reading = (line, reply)
            synth.speak(line)
            return
        }
        switch body as? String {
        case "start":
            start(reply)
        case "stop":
            guard input != nil && waiting == nil else {
                reply(nil, "No active recording")
                return
            }
            stopMicrophone()
            waiting = reply
            input?.endAudio()
            if let text = finalText { finish(text) }
            let id = generation
            DispatchQueue.main.asyncAfter(deadline: .now() + 8) { [weak self] in
                guard let self, self.generation == id, self.waiting != nil else { return }
                self.cancel()
            }
        case "cancel":
            cancel()
            reply(true, nil)
        default:
            reply(nil, "Unknown voice action")
        }
    }

    private func start(_ reply: @escaping Reply) {
        cancel()
        if audio.recordPermission == .undetermined {
            audio.requestRecordPermission { _ in }
            reply(nil, "Repeat after microphone permission")
            return
        }
        if SFSpeechRecognizer.authorizationStatus() == .notDetermined {
            SFSpeechRecognizer.requestAuthorization { _ in }
            reply(nil, "Repeat after speech permission")
            return
        }
        guard audio.recordPermission == .granted,
              SFSpeechRecognizer.authorizationStatus() == .authorized,
              let recognizer, recognizer.isAvailable, recognizer.supportsOnDeviceRecognition else {
            reply(nil, "Local English speech unavailable")
            return
        }
        let id = generation
        let request = SFSpeechAudioBufferRecognitionRequest()
        request.requiresOnDeviceRecognition = true
        request.shouldReportPartialResults = false
        let capture = AVAudioEngine()
        do {
            try audio.setCategory(.playAndRecord, mode: .measurement, options: [.defaultToSpeaker, .mixWithOthers])
            try audio.setActive(true)
            let mic = capture.inputNode
            let format = mic.outputFormat(forBus: 0)
            guard format.sampleRate > 0, format.channelCount > 0 else {
                try? audio.setActive(false)
                reply(nil, "No audio input")
                return
            }
            mic.installTap(onBus: 0, bufferSize: 1024, format: format) { buffer, _ in
                request.append(buffer)
            }
            engine = capture
            input = request
            task = recognizer.recognitionTask(with: request) { [weak self] result, error in
                DispatchQueue.main.async {
                    guard let self, self.generation == id else { return }
                    if let result, result.isFinal {
                        self.stopMicrophone()
                        let text = result.bestTranscription.formattedString
                        if self.waiting != nil { self.finish(text) }
                        else { self.finalText = text }
                    } else if error != nil && self.finalText == nil {
                        self.cancel()
                    }
                }
            }
            capture.prepare()
            try capture.start()
            // Also stop if the web content process stalls while holding the mic.
            DispatchQueue.main.asyncAfter(deadline: .now() + 31) { [weak self] in
                guard let self, self.generation == id, self.engine != nil else { return }
                self.cancel()
            }
            reply(true, nil)
        } catch {
            cancel()
            reply(nil, "Unable to record")
        }
    }

    private func stopMicrophone() {
        guard let capture = engine else { return }
        capture.stop()
        capture.inputNode.removeTap(onBus: 0)
        engine = nil
        try? audio.setActive(false, options: .notifyOthersOnDeactivation)
    }

    private func finish(_ text: String) {
        let reply = waiting
        waiting = nil
        cancel()
        reply?(text, nil)
    }

    func cancel() {
        generation += 1
        stopMicrophone()
        stopReading()
        task?.cancel()
        task = nil
        input = nil
        finalText = nil
        let pending = waiting
        waiting = nil
        pending?(nil, "Recording cancelled")
    }
}
