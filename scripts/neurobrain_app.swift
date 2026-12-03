// The NeuroBrain Dock app: runs `python -m neurobrain.app` as its child, so that
// macOS asks Screen Recording permission for this app, and quitting stops everything.
import AppKit
import CoreGraphics

@MainActor final class App: NSObject, NSApplicationDelegate {
    var child: Process?
    let page = URL(string: "http://127.0.0.1:8765")!

    func setting(_ key: String) -> String {
        Bundle.main.object(forInfoDictionaryKey: key) as? String ?? ""
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        let menu = NSMenu(), appMenu = NSMenu(), top = NSMenuItem()
        appMenu.addItem(withTitle: "Open NeuroBrain page", action: #selector(openPage), keyEquivalent: "o").target = self
        appMenu.addItem(.separator())
        appMenu.addItem(withTitle: "Quit NeuroBrain", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        top.submenu = appMenu
        menu.addItem(top)
        NSApplication.shared.mainMenu = menu
        // Lists this app under Screen Recording and shows the system prompt once. The user decides.
        if !CGPreflightScreenCaptureAccess() { _ = CGRequestScreenCaptureAccess() }

        let root = setting("NeuroBrainRoot"), data = setting("NeuroBrainData")
        let process = Process()
        process.executableURL = URL(fileURLWithPath: setting("NeuroBrainPython"))
        process.arguments = ["-m", "neurobrain.app",
                             "--db", data + "/.neurobrain/observations.sqlite3",
                             "--notes-root", data + "/examples/notes"]
        process.currentDirectoryURL = URL(fileURLWithPath: root)
        var environment = ProcessInfo.processInfo.environment
        environment["PYTHONPATH"] = root + "/src"
        process.environment = environment
        let log = root + "/.neurobrain/app.log"
        if !FileManager.default.fileExists(atPath: log) {
            FileManager.default.createFile(atPath: log, contents: nil, attributes: [.posixPermissions: 0o600])
        }
        if let handle = FileHandle(forWritingAtPath: log) {
            _ = try? handle.seekToEnd()
            process.standardOutput = handle
            process.standardError = handle
        }
        process.terminationHandler = { _ in
            DispatchQueue.main.async { MainActor.assumeIsolated { self.stopped() } }
        }
        do { try process.run(); child = process } catch { stopped() }
    }

    func stopped() {
        guard child?.isRunning != true else { return }
        child = nil
        let alert = NSAlert()
        alert.messageText = "NeuroBrain stopped"
        alert.informativeText = "It may already be open, or something went wrong. Details are in .neurobrain/app.log."
        alert.runModal()
        NSApplication.shared.terminate(nil)
    }

    @objc func openPage() { NSWorkspace.shared.open(page) }

    // Clicking the Dock icon again brings the page back.
    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        openPage()
        return false
    }

    func applicationWillTerminate(_ notification: Notification) {
        child?.terminationHandler = nil
        child?.terminate()
    }
}

@main struct NeuroBrainApp {
    @MainActor static func main() {
        let app = NSApplication.shared
        let delegate = App()
        app.delegate = delegate
        app.setActivationPolicy(.regular)
        app.run()
    }
}
