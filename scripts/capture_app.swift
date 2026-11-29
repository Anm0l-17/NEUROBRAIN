// Menu-bar host: shows the capture state and runs the Python capture host as its child,
// so that macOS Screen Recording permission is asked for this app, not for Python.
import AppKit
import CoreGraphics

@MainActor final class Host: NSObject, NSApplicationDelegate {
    let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
    let counts = NSMenuItem(title: "Not started", action: nil, keyEquivalent: "")
    // Why capture was refused or stopped; kept until Resume.
    let reason = NSMenuItem(title: "", action: nil, keyEquivalent: "")
    var child: Process?
    var buffer = Data()

    func setting(_ key: String) -> String {
        Bundle.main.object(forInfoDictionaryKey: key) as? String ?? ""
    }

    // The same checkout, interpreter and pause marker as the command line.
    func python(_ arguments: [String]) -> Process {
        let process = Process()
        process.executableURL = URL(fileURLWithPath: setting("NeuroBrainPython"))
        process.arguments = arguments
        process.currentDirectoryURL = URL(fileURLWithPath: setting("NeuroBrainRoot"))
        var environment = ProcessInfo.processInfo.environment
        environment["PYTHONPATH"] = setting("NeuroBrainRoot") + "/src"
        process.environment = environment
        return process
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        let menu = NSMenu()
        reason.isHidden = true
        menu.addItem(reason)
        menu.addItem(counts)
        menu.addItem(.separator())
        for (title, action) in [("Pause", #selector(pause)), ("Resume", #selector(resume)), ("Quit", #selector(quit))] {
            let entry = NSMenuItem(title: title, action: action, keyEquivalent: "")
            entry.target = self
            menu.addItem(entry)
        }
        item.menu = menu
        item.button?.title = "NB starting"
        // Lists this app under Screen Recording and shows the system prompt. The user decides.
        if !CGPreflightScreenCaptureAccess() { _ = CGRequestScreenCaptureAccess() }
        start()
    }

    func start() {
        let process = python(["-m", "neurobrain.host"])
        let output = Pipe()
        process.standardOutput = output
        // Refusals and errors, so that a stopped host can be diagnosed.
        let log = setting("NeuroBrainRoot") + "/.neurobrain/host.log"
        if !FileManager.default.fileExists(atPath: log) {
            FileManager.default.createFile(atPath: log, contents: nil, attributes: [.posixPermissions: 0o600])
        }
        if let handle = FileHandle(forWritingAtPath: log) {
            _ = try? handle.seekToEnd()
            process.standardError = handle
        }
        output.fileHandleForReading.readabilityHandler = { handle in
            let data = handle.availableData
            if data.isEmpty { handle.readabilityHandler = nil; return }
            DispatchQueue.main.async { MainActor.assumeIsolated { self.receive(data) } }
        }
        process.terminationHandler = { _ in
            // After the last status line has been shown.
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) {
                MainActor.assumeIsolated { self.stopped() }
            }
        }
        do { try process.run(); child = process } catch { stopped() }
    }

    func receive(_ data: Data) {
        buffer.append(data)
        while let end = buffer.firstIndex(of: 10) {
            let line = Data(buffer[buffer.startIndex..<end])
            buffer = Data(buffer[buffer.index(after: end)...])
            guard let status = try? JSONSerialization.jsonObject(with: line) as? [String: Any] else { continue }
            if let refused = status["refused"] as? String {
                explain(refused)
                continue
            }
            guard let state = status["state"] as? String else { continue }
            let titles = ["recording": "● NB recording", "paused": "NB paused",
                          "consent-error": "⚠ NB consent file", "nothing-allowed": "NB no apps allowed",
                          "cannot-read": "⚠ NB cannot read windows"]
            item.button?.title = titles[state] ?? "⚠ NB \(state)"
            counts.title = ["saved", "queued", "failed", "dropped", "read_errors"]
                .map { "\($0) \(status[$0] as? Int ?? 0)" }.joined(separator: " · ")
        }
    }

    func explain(_ text: String) {
        reason.title = text
        reason.isHidden = text.isEmpty
    }

    // Never leaves "recording" on screen once the host has gone.
    func stopped() {
        child = nil
        item.button?.title = "⚠ NB stopped"
    }

    func consent(_ action: String) {
        let process = python(["-m", "neurobrain", "consent", action])
        process.standardOutput = FileHandle.nullDevice
        do {
            try process.run()
            process.waitUntilExit()
            if process.terminationStatus != 0 { throw CocoaError(.executableLoad) }
        } catch {
            // A pause that did not happen must not look like one: stop capture instead.
            child?.terminate()
            explain("Could not \(action); capture stopped")
        }
    }

    @objc func pause() { consent("pause") }
    @objc func resume() {
        explain("")
        consent("resume")
        if child == nil { start() }
    }
    @objc func quit() { NSApplication.shared.terminate(nil) }

    func applicationWillTerminate(_ notification: Notification) { child?.terminate() }
}

@main struct CaptureApp {
    @MainActor static func main() {
        let app = NSApplication.shared
        let host = Host()
        app.delegate = host
        app.setActivationPolicy(.accessory)
        app.run()
    }
}
