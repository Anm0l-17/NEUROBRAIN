// Gate fixture: a window with a chosen title showing a text file, under a fictional
// bundle ID. Usage: open Stub.app --args "Window Title" /absolute/path/to/fixture.txt
import AppKit

@MainActor final class CloseQuits: NSObject, NSApplicationDelegate {
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
}

@main struct StubApp {
    @MainActor static func main() {
        let args = CommandLine.arguments
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let delegate = CloseQuits()
        app.delegate = delegate
        let window = NSWindow(contentRect: NSRect(x: 200, y: 200, width: 900, height: 500),
                              styleMask: [.titled, .closable], backing: .buffered, defer: false)
        window.title = args.count > 1 ? args[1] : "Fixture"
        let text = args.count > 2 ? (try? String(contentsOfFile: args[2], encoding: .utf8)) : nil
        let label = NSTextField(wrappingLabelWithString: text ?? "No fixture file given")
        label.font = .monospacedSystemFont(ofSize: 22, weight: .regular)
        label.frame = NSRect(x: 24, y: 24, width: 852, height: 452)
        window.contentView?.addSubview(label)
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        app.run()
    }
}
