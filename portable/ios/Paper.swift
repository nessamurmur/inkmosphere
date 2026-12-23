import UIKit
import WebKit

@main
final class PaperApp: UIResponder, UIApplicationDelegate {
    func application(_ app: UIApplication, didFinishLaunchingWithOptions options:
                     [UIApplication.LaunchOptionsKey: Any]? = nil) -> Bool {
        app.shortcutItems = [
            UIApplicationShortcutItem(type: "sample", localizedTitle: "Example diagram"),
            UIApplicationShortcutItem(type: "drawing", localizedTitle: "My paper")
        ]
        return true
    }

    func application(_ app: UIApplication, configurationForConnecting session: UISceneSession,
                     options: UIScene.ConnectionOptions) -> UISceneConfiguration {
        let config = UISceneConfiguration(name: nil, sessionRole: session.role)
        config.delegateClass = PaperScene.self
        return config
    }
}

final class PaperScene: UIResponder, UIWindowSceneDelegate {
    var window: UIWindow?

    func scene(_ scene: UIScene, willConnectTo session: UISceneSession, options: UIScene.ConnectionOptions) {
        guard let screen = scene as? UIWindowScene else { return }
        window = UIWindow(windowScene: screen)
        show(options.shortcutItem?.type == "sample")
        window?.makeKeyAndVisible()
    }

    private func show(_ sample: Bool) {
        let page = PaperController()
        page.sample = sample
        window?.rootViewController = page
    }

    func windowScene(_ scene: UIWindowScene, performActionFor item: UIApplicationShortcutItem,
                     completionHandler: @escaping (Bool) -> Void) {
        show(item.type == "sample")
        completionHandler(true)
    }

    func sceneWillResignActive(_ scene: UIScene) {
        (window?.rootViewController as? PaperController)?.cancel()
    }
}

private final class Receiver: NSObject, WKScriptMessageHandlerWithReply {
    weak var owner: PaperController?
    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage,
                               replyHandler: @escaping (Any?, String?) -> Void) {
        guard let owner, message.frameInfo.isMainFrame, message.webView === owner.web,
              message.webView?.url?.standardizedFileURL == owner.entry.standardizedFileURL else {
            replyHandler(nil, "Paper unavailable")
            return
        }
        owner.handle(message, replyHandler)
    }
}

final class PaperController: UIViewController, WKNavigationDelegate {
    fileprivate let entry = Bundle.main.url(forResource: "index", withExtension: "html", subdirectory: "generated")!
    fileprivate var web: WKWebView!
    private let voice = OfflineSpeech()
    private var openedFile: Data?
    private var opened = false
    var sample = false

    override var prefersStatusBarHidden: Bool { true }
    override var prefersHomeIndicatorAutoHidden: Bool { true }

    override func viewDidLoad() {
        super.viewDidLoad()
        let receiver = Receiver()
        receiver.owner = self
        let config = WKWebViewConfiguration()
        let channel = config.userContentController
        for name in ["ink", "journal", "offlineSpeech", "announce"] {
            channel.addScriptMessageHandler(receiver, contentWorld: .page, name: name)
        }
        let flags = "window.inkExample=\(sample);window.inkScreenReader=\(UIAccessibility.isVoiceOverRunning);"
        channel.addUserScript(WKUserScript(source: flags, injectionTime: .atDocumentStart, forMainFrameOnly: true))
        web = WKWebView(frame: view.bounds, configuration: config)
        web.autoresizingMask = [.flexibleWidth, .flexibleHeight]
        web.navigationDelegate = self
        web.scrollView.contentInsetAdjustmentBehavior = .never
        web.scrollView.isScrollEnabled = false
        web.isOpaque = false
        view.backgroundColor = UIColor(red: 253/255, green: 252/255, blue: 248/255, alpha: 1)
        view.addSubview(web)
        view.isAccessibilityElement = true
        view.accessibilityLabel = "Inkmosphere paper"
        let actions = [("Start recording","start"), ("Stop recording","stop"),
                       ("Cancel recording","cancel"), ("Read voice note","read"),
                       ("Share with agent","share"), ("Play or stop diagram","play")]
        view.accessibilityCustomActions = actions.map { label, command in
            UIAccessibilityCustomAction(name: label) { [weak self] _ in
                guard let self, self.active else { return false }
                self.web.evaluateJavaScript("window.dispatchEvent(new CustomEvent('inkcommand',{detail:'\(command)'}))")
                return true
            }
        }
        NotificationCenter.default.addObserver(self, selector: #selector(exploration),
            name: UIAccessibility.voiceOverStatusDidChangeNotification, object: nil)
        web.loadFileURL(entry, allowingReadAccessTo: entry.deletingLastPathComponent())
    }

    private var active: Bool { view.window?.windowScene?.activationState == .foregroundActive }

    @objc private func exploration() {
        let enabled = UIAccessibility.isVoiceOverRunning
        if enabled { cancel() }
        web.evaluateJavaScript("window.dispatchEvent(new CustomEvent('inkexplore',{detail:\(enabled)}))")
    }

    func cancel() {
        voice.cancel()
        web?.evaluateJavaScript("window.dispatchEvent(new Event('blur'))")
    }

    override func viewWillDisappear(_ animated: Bool) {
        cancel()
        super.viewWillDisappear(animated)
    }

    func webView(_ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        decisionHandler(navigationAction.request.url?.standardizedFileURL == entry.standardizedFileURL ? .allow : .cancel)
    }

    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        cancel()
        webView.loadFileURL(entry, allowingReadAccessTo: entry.deletingLastPathComponent())
    }

    fileprivate func handle(_ message: WKScriptMessage, _ reply: @escaping OfflineSpeech.Reply) {
        if message.name == "journal" {
            do { reply(try journal(message.body), nil) }
            catch { reply(nil, "Cannot open or save this paper") }
            return
        }
        if message.name == "announce" {
            if active, UIAccessibility.isVoiceOverRunning, let text = message.body as? String {
                UIAccessibility.post(notification: .announcement, argument: String(text.prefix(200)))
            }
            reply(true, nil)
            return
        }
        guard active else { reply(nil, "Paper is in the background"); return }
        if message.name == "offlineSpeech" { voice.receive(message.body, reply); return }
        guard message.name == "ink", presentedViewController == nil,
              let encoded = message.body as? String, encoded.utf8.count <= 24 * 1024 * 1024,
              let data = Data(base64Encoded: encoded), data.starts(with: [137,80,78,71,13,10,26,10]),
              let image = UIImage(data: data) else { reply(nil, "Invalid image"); return }
        let share = UIActivityViewController(activityItems: [image], applicationActivities: nil)
        share.popoverPresentationController?.sourceView = view
        share.popoverPresentationController?.sourceRect = CGRect(x: view.bounds.midX, y: view.bounds.midY, width: 1, height: 1)
        present(share, animated: true)
        reply(true, nil)
    }

    private func journal(_ raw: Any) throws -> Any {
        guard let args = raw as? [String: Any], args["sample"] as? Bool == sample,
              let op = args["op"] as? String else { throw CocoaError(.fileReadCorruptFile) }
        var dir = try FileManager.default.url(for: .applicationSupportDirectory, in: .userDomainMask,
                                              appropriateFor: nil, create: true)
        var options = URLResourceValues()
        options.isExcludedFromBackup = true
        try dir.setResourceValues(options)
        let file = dir.appendingPathComponent(sample ? "sample.json" : "page.json")
        // The Blood editor validates and serializes the journal. Keep the
        // previous bytes here to refuse a stale write after a file change.
        let current: Data?
        if FileManager.default.fileExists(atPath: file.path) {
            current = try Data(contentsOf: file)
        } else {
            current = nil
        }
        if op == "open" {
            guard let text = String(data: current ?? Data("[]".utf8), encoding: .utf8)
                else { throw CocoaError(.fileReadCorruptFile) }
            openedFile = current
            opened = true
            return text
        }
        guard op == "replace", opened, current == openedFile, let text = args["contents"] as? String
            else { throw CocoaError(.fileWriteUnknown) }
        let next = Data(text.utf8)
        try next.write(to: file, options: [.atomic, .completeFileProtection])
        openedFile = next
        return true
    }
}
