// A private loopback window. Only the launcher knows the random page key.
// The MCP subprocess can read one explicitly shared capture, never the journal.
package main

import (
	"context"
	"crypto/rand"
	"embed"
	"encoding/hex"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"log"
	"net"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"
	"sync"
	"time"
)

//go:embed assets
var files embed.FS

//go:embed version.json
var versionJSON []byte

var release struct {
	Version string `json:"version"`
	Build   int    `json:"build"`
}

func init() {
	if json.Unmarshal(versionJSON, &release) != nil || release.Version == "" || release.Build < 1 {
		panic("Invalid embedded release metadata")
	}
}

const address = "127.0.0.1:49837"
const origin = "http://" + address
const maxBody = 32 << 20

type object = map[string]any
type server struct {
	sync.Mutex
	key, tab string
	sample   bool
	book     *journal
	active   *share
	chat     *conversation
	ticket   uint64
	model    string
	voice    *hostVoice
	stop     func()
}

func token() string {
	var b [16]byte
	_, _ = rand.Read(b[:])
	b[6] = b[6]&0x0f | 0x40
	b[8] = b[8]&0x3f | 0x80
	h := hex.EncodeToString(b[:])
	return h[:8] + "-" + h[8:12] + "-" + h[12:16] + "-" + h[16:20] + "-" + h[20:]
}
func (s *server) paper(ctx context.Context, body io.Reader) (any, error) {
	var cmd struct {
		Op      string
		Tab     string
		Event   event
		ID      string
		Picture snapshot
		Ticket  uint64
		Device  bool
	}
	if err := json.NewDecoder(body).Decode(&cmd); err != nil {
		return nil, errors.New("bad input")
	}
	if cmd.Op == "open" {
		s.tab = token()
		s.ticket = 0
		s.active = nil
		return object{"tab": s.tab, "events": s.book.events, "sample": s.sample, "connected": s.chat != nil}, nil
	}
	if s.tab == "" || s.tab != cmd.Tab {
		return nil, errors.New("another window opened this sheet")
	}
	switch cmd.Op {
	case "close":
		s.active = nil
		s.tab = ""
		// A reload opens its own tab before the grace period expires.
		if s.stop != nil {
			time.AfterFunc(5*time.Second, func() {
				s.Lock()
				defer s.Unlock()
				if s.tab == "" {
					s.stop()
				}
			})
		}
	case "save":
		s.active = nil
		if err := s.book.append(cmd.Event); err != nil {
			return nil, err
		}
	case "withdraw":
		if s.active != nil && s.active.id == cmd.ID {
			s.active = nil
		}
	case "share", "ask":
		if !cmd.Picture.valid(len(s.book.events)) {
			return nil, errors.New("stale or empty share")
		}
		a := &share{id: token(), readID: token(), snap: cmd.Picture, expires: time.Now().Add(5 * time.Minute)}
		if cmd.Op == "ask" {
			if s.chat == nil || cmd.Ticket <= s.ticket {
				return nil, errors.New("no active conversation or repeated request")
			}
			s.ticket = cmd.Ticket
			a.delivery = "offered"
			if !s.chat.send(object{"kind": "offer", "id": a.id}) {
				return nil, errors.New("chat unavailable. Nothing sent")
			}
		}
		s.active = a
		time.AfterFunc(5*time.Minute, func() {
			s.Lock()
			defer s.Unlock()
			if s.active != nil && s.active.expired() {
				s.active = nil
			}
		})
		return object{"id": a.id}, nil
	case "listen":
		reply, err := s.listen(cmd.ID, cmd.Device)
		if job, ok := reply.(speechJob); ok {
			return s.renderAnswer(ctx, job, s.voice.speak)
		}
		return reply, err
	case "poll":
		if s.active == nil || s.active.expired() || s.active.id != cmd.ID {
			return object{"expired": true}, nil
		}
		if s.canListen(cmd.ID) {
			return object{"answer": true}, nil
		}
		if s.active.proposal != nil {
			edit := s.active.proposal
			s.active = nil
			return object{"proposal": edit}, nil
		}
		if delivery := s.active.delivery; delivery != "" {
			if delivery == "unavailable" || delivery == "uncertain" {
				s.active = nil
			}
			return object{"delivery": delivery}, nil
		}
	default:
		return nil, errors.New("unknown request")
	}
	return object{"ok": true}, nil
}

func (s *server) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	if r.Host != address {
		http.NotFound(w, r)
		return
	}
	w.Header().Set("Referrer-Policy", "no-referrer")
	w.Header().Set("X-Content-Type-Options", "nosniff")
	w.Header().Set("Cache-Control", "no-store")
	w.Header().Set("Content-Security-Policy", "default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; worker-src blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
	w.Header().Set("Permissions-Policy", "microphone=(self), camera=(), geolocation=()")
	if r.Method == "GET" {
		name := strings.TrimPrefix(r.URL.Path, "/")
		if name == "" {
			name = "index.html"
		}
		if name == "favicon.ico" {
			w.WriteHeader(http.StatusNoContent)
			return
		}
		if name == "model.tar.gz" {
			f, err := os.Open(s.model)
			if err != nil {
				http.NotFound(w, r)
				return
			}
			defer f.Close()
			w.Header().Set("Content-Type", "application/gzip")
			_, _ = io.Copy(w, f)
			return
		}
		data, err := files.ReadFile("assets/" + name)
		if err != nil {
			http.NotFound(w, r)
			return
		}
		kind := map[string]string{".js": "text/javascript", ".wasm": "application/wasm", ".bin": "application/octet-stream", ".css": "text/css", ".html": "text/html; charset=utf-8", ".json": "application/json"}[filepath.Ext(name)]
		if kind == "" {
			http.NotFound(w, r)
			return
		}
		w.Header().Set("Content-Type", kind)
		_, _ = w.Write(data)
		return
	}
	if r.Method != "POST" || r.Header.Get("Content-Type") != "application/json" {
		http.NotFound(w, r)
		return
	}
	r.Body = http.MaxBytesReader(w, r.Body, maxBody)
	s.Lock()
	defer s.Unlock()
	w.Header().Set("Content-Type", "application/json")
	var res any
	var err error
	switch {
	case r.URL.Path == "/paper":
		if s.key == "" || r.Header.Get("X-Inkmosphere") != s.key || r.Header.Get("Origin") != origin {
			err = errors.New("open the window using the launcher")
		} else {
			res, err = s.paper(r.Context(), r.Body)
		}
	case r.URL.Path == "/tool" && r.Header.Get("Origin") == "" && r.Header.Get("Sec-Fetch-Site") == "":
		var req toolRequest
		err = json.NewDecoder(r.Body).Decode(&req)
		if err == nil {
			res = s.tool(req)
		}
	default:
		http.NotFound(w, r)
		return
	}
	if err != nil {
		w.WriteHeader(409)
		res = object{"error": err.Error()}
	}
	_ = json.NewEncoder(w).Encode(res)
}

func openBrowser(url string) error {
	var cmd *exec.Cmd
	switch runtime.GOOS {
	case "darwin":
		cmd = exec.Command("open", url)
	case "windows":
		cmd = exec.Command("rundll32.exe", "url.dll,FileProtocolHandler", url)
	default:
		cmd = exec.Command("xdg-open", url)
	}
	if err := cmd.Start(); err != nil {
		return err
	}
	go func() { _ = cmd.Wait() }()
	return nil
}

func main() {
	log.SetFlags(0)
	if len(os.Args) > 1 && (os.Args[1] == "install" || os.Args[1] == "unlink") {
		if err := setup(os.Args[1], os.Args[2:]); err != nil && !errors.Is(err, flag.ErrHelp) {
			log.Fatal(err)
		}
		return
	}
	if len(os.Args) == 2 && os.Args[1] == "--version" {
		fmt.Printf("Inkmosphere %s (build %d, %s/%s)\n", release.Version, release.Build, runtime.GOOS, runtime.GOARCH)
		return
	}
	if len(os.Args) == 2 && os.Args[1] == "mcp" {
		stdio()
		return
	}
	sample := flag.Bool("sample", false, "open the editable project example separately")
	manual := flag.Bool("no-open", false, "print a private link instead of opening the browser")
	connected := flag.Bool("conversation", false, "open from the agent's conversation plugin over its private pipes")
	phone := flag.Bool("phone", false, "open the linked sheet on one paired Android device from Linux")
	key := flag.String("paper-key", "", "local journal key provided by the conversation plugin")
	dir := flag.String("data", "", "directory for this user's paper")
	flag.Parse()
	if *phone && (!*connected || runtime.GOOS != "linux") {
		log.Fatal("Use /paper phone in your OpenCode chat on Linux")
	}
	if flag.NArg() != 0 {
		log.Fatal("Use --sample, --data DIR, or mcp")
	}
	if *key != "" && (!*connected || *dir != "") {
		log.Fatal("Only the linked launcher can choose a paper key")
	}
	if *dir == "" {
		root, err := os.UserConfigDir()
		if err != nil {
			log.Fatal(err)
		}
		*dir = filepath.Join(root, "Inkmosphere", "sheets")
		if *connected {
			*dir, err = linkedDirectory(*dir, *key)
			if err != nil {
				log.Fatal(err)
			}
		}
	}
	ln, err := net.Listen("tcp4", address)
	if err != nil {
		log.Fatal("Close the running Inkmosphere launcher before opening another sheet. ", err)
	}
	if err = os.MkdirAll(*dir, 0700); err != nil {
		log.Fatal(err)
	}
	name := "page.paper"
	if *sample {
		name = "sample.paper"
	}
	book, err := openJournal(filepath.Join(*dir, name))
	if err != nil {
		log.Fatal(err)
	}
	exe, err := os.Executable()
	if err != nil {
		log.Fatal(err)
	}
	folder := filepath.Dir(exe)
	if filepath.Base(folder) == "MacOS" {
		folder = filepath.Join(folder, "..", "Resources")
	}
	app := &server{sample: *sample, book: book, model: filepath.Join(folder, "speech", "model.tar.gz")}
	if !*phone {
		app.key = token()
	}
	url := origin + "/#" + app.key
	host := &http.Server{Handler: app, ReadHeaderTimeout: 5 * time.Second, ReadTimeout: 30 * time.Second, WriteTimeout: 90 * time.Second}
	if *connected {
		app.voice = readVoice()
		if *manual || !isPipe(os.Stdin) || !isPipe(os.Stdout) {
			log.Fatal("Open connected paper from your coding chat")
		}
		app.stop = func() { _ = host.Close() }
		app.chat = newConversation()
		if *phone {
			conn, err := connectPhone(context.Background())
			if err != nil {
				log.Fatal(err)
			}
			defer conn.Close()
			go app.servePhone(conn)
		} else if err := openBrowser(url); err != nil {
			log.Fatal("Cannot open a browser here")
		}
		go app.serveConversation(os.Stdin, os.Stdout)
	} else {
		fmt.Println("Inkmosphere  ·  Hold V to dictate. Space plays the arrows. Ctrl+Shift+Enter copies a picture. Ctrl+Enter copies an MCP request. Keep this launcher open.")
		fmt.Println("For direct voice and drawing, close this page and use /paper in your configured OpenCode chat.")
		if *manual || openBrowser(url) != nil {
			fmt.Println("Open this private link on this computer:", url)
		} else {
			app.stop = func() { _ = host.Close() }
		}
	}
	if err = host.Serve(ln); err != nil && err != http.ErrServerClosed {
		log.Fatal(err)
	}
}
