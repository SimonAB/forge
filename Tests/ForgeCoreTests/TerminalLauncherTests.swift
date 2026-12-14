import Foundation
import Testing

@testable import ForgeCore

@Suite("Terminal launcher escaping and command building")
struct TerminalLauncherTests {

    @Test("shellSingleQuoted wraps and neutralises adversarial shell metacharacters")
    func shellSingleQuotedNeutralisesAdversarialInput() {
        let adversarial = "/tmp/dir with spaces/$(touch /tmp/pwn)/`id`/$HOME/\"q\"/a'b\\c\nrm -rf /"
        let quoted = TerminalLauncher.shellSingleQuoted(adversarial)

        #expect(quoted.hasPrefix("'"))
        #expect(quoted.hasSuffix("'"))
        #expect(quoted == "'/tmp/dir with spaces/$(touch /tmp/pwn)/`id`/$HOME/\"q\"/a'\\''b\\c\nrm -rf /'")
    }

    @Test("buildRunScriptBody uses single quotes for PATH and cd")
    func buildRunScriptBodyUsesSingleQuotes() {
        let evilPath = "/usr/bin:/tmp/$(touch /tmp/pwn):`id`:$HOME:\"quote\"\\slash\ninjected"
        let evilWD = "/Users/me/$(touch /tmp/pwn)/`whoami`/$USER/O'Brien \"lab\"\\1\necho pwned"

        let script = TerminalLauncher.buildRunScriptBody(
            command: "echo ok",
            workingDirectory: evilWD,
            augmentedPATH: evilPath
        )

        #expect(script.contains("export PATH=\(TerminalLauncher.shellSingleQuoted(evilPath))\n"))
        #expect(script.contains("cd \(TerminalLauncher.shellSingleQuoted(evilWD))\n"))
        #expect(!script.contains("export PATH=\""))
        #expect(!script.contains("cd \""))
    }

    @Test("buildRunScriptBody emits true when workingDirectory is nil or empty")
    func buildRunScriptBodyHandlesMissingWorkingDirectory() {
        let nilScript = TerminalLauncher.buildRunScriptBody(
            command: "echo ok",
            workingDirectory: nil,
            augmentedPATH: "/usr/bin"
        )
        let emptyScript = TerminalLauncher.buildRunScriptBody(
            command: "echo ok",
            workingDirectory: "",
            augmentedPATH: "/usr/bin"
        )

        #expect(nilScript.contains("\ntrue\n"))
        #expect(emptyScript.contains("\ntrue\n"))
    }

    @Test("escapeAppleScript escapes backslashes, quotes, CR, and LF")
    func escapeAppleScriptPreventsStringBreakout() {
        let adversarial = "Terminal\\\" & (do shell script \"touch /tmp/pwn\")\r\ntell application \"Finder\""
        let escaped = TerminalLauncher.escapeAppleScript(adversarial)

        #expect(escaped == #"Terminal\\\" & (do shell script \"touch /tmp/pwn\")\r\ntell application \"Finder\""#)
        #expect(!escaped.contains("\n"))
        #expect(!escaped.contains("\r"))
    }

    @Test("newTabAppleScript escapes adversarial appName and shellCommand")
    func newTabAppleScriptEscapesBothInputs() {
        let evilApp = "Terminal\" to quit\ndo shell script \"id\"\r\\x"
        let evilCmd = "/opt/homebrew/bin/zsh '/tmp/$(touch /tmp/pwn)\n\"\\'"

        let script = TerminalLauncher.newTabAppleScript(appName: evilApp, shellCommand: evilCmd)
        let lines = script.split(separator: "\n", omittingEmptySubsequences: false)

        // Exact line count proves neither appName nor shellCommand injected raw newlines.
        #expect(lines.count == 8)
        #expect(lines[0] == "tell application \"\(TerminalLauncher.escapeAppleScript(evilApp))\" to activate")
        #expect(lines[5] == "    keystroke \"\(TerminalLauncher.escapeAppleScript(evilCmd))\"")
    }

    @Test("ghosttyScriptAppleScript single-quotes script path and escapes AppleScript string")
    func ghosttyScriptAppleScriptNeutralisesPathInjection() {
        let evilPath = "/tmp/$(touch /tmp/pwn)/`id`/$HOME/O'Brien\"dir\\\nline2.sh"
        let script = TerminalLauncher.ghosttyScriptAppleScript(scriptPath: evilPath)

        let expectedCommand = "/opt/homebrew/bin/zsh \(TerminalLauncher.shellSingleQuoted(evilPath))"
        let expectedAppleScriptCommand = TerminalLauncher.escapeAppleScript(expectedCommand)

        #expect(script.contains("set command of cfg to \"\(expectedAppleScriptCommand)\""))
        #expect(!script.contains("/opt/homebrew/bin/zsh \\\""))
    }

    @Test("escapeForWarpYamlDoubleQuoted escapes backslash, quote, CR, LF, and tab")
    func escapeForWarpYamlDoubleQuotedEscapesControlChars() {
        let adversarial = "/tmp/a\"b\\c\r\n\t- exec: pwn"
        let escaped = TerminalLauncher.escapeForWarpYamlDoubleQuoted(adversarial)

        #expect(escaped == #"/tmp/a\"b\\c\r\n\t- exec: pwn"#)
        #expect(!escaped.contains("\n"))
        #expect(!escaped.contains("\r"))
        #expect(!escaped.contains("\t"))
    }

    @Test("warpRunScriptYaml uses single-quoted shell path and YAML-escaped scalars")
    func warpRunScriptYamlPreventsShellAndYamlInjection() {
        let evilHome = "/Users/me/dir\"\\\n- exec: pwn"
        let evilScript = "/tmp/$(touch /tmp/pwn)/`id`/$HOME/O'Brien \"x\"\\y\nfoo.sh"

        let yaml = TerminalLauncher.warpRunScriptYaml(
            configName: "forge-12345678",
            homeDirectory: evilHome,
            scriptPath: evilScript
        )

        let expectedExec = TerminalLauncher.escapeForWarpYamlDoubleQuoted(
            "/opt/homebrew/bin/zsh \(TerminalLauncher.shellSingleQuoted(evilScript))"
        )
        let expectedCwd = TerminalLauncher.escapeForWarpYamlDoubleQuoted(evilHome)

        // Exact line count proves no YAML line injection occurred.
        #expect(yaml.split(separator: "\n", omittingEmptySubsequences: false).count == 8)
        #expect(yaml.contains("cwd: \"\(expectedCwd)\""))
        #expect(yaml.contains("- exec: \"\(expectedExec)\""))
        #expect(!yaml.contains("/opt/homebrew/bin/zsh \\\""))
    }

    @Test("warpOpenNeovimYaml uses single-quoted shell file path and YAML-escaped scalars")
    func warpOpenNeovimYamlPreventsShellAndYamlInjection() {
        let wd = "/Users/me/proj $(touch /tmp/pwn)"
        let file = "\(wd)/sub/`id`/$HOME/O'Brien \"doc\"\\1\n.md"

        let yaml = TerminalLauncher.warpOpenNeovimYaml(
            configName: "forge-nvim-12345678",
            workingDirectory: wd,
            filePath: file
        )

        let expectedTarget = "sub/`id`/$HOME/O'Brien \"doc\"\\1\n.md"
        let expectedExec = TerminalLauncher.escapeForWarpYamlDoubleQuoted(
            "vim \(TerminalLauncher.shellSingleQuoted(expectedTarget))"
        )
        let expectedCwd = TerminalLauncher.escapeForWarpYamlDoubleQuoted(wd)

        #expect(yaml.split(separator: "\n", omittingEmptySubsequences: false).count == 8)
        #expect(yaml.contains("cwd: \"\(expectedCwd)\""))
        #expect(yaml.contains("- exec: \"\(expectedExec)\""))
        #expect(!yaml.contains("vim \\\""))
    }

    @Test("zshCCommand single-quotes neovim invocation to prevent outer shell expansion")
    func zshCCommandSingleQuotesInvocation() {
        let wd = "/tmp/$(touch /tmp/pwn)/`id`"
        let file = "\(wd)/O'Brien $HOME.md"
        let line = TerminalLauncher.neovimShellInvocation(filePath: file, workingDirectory: wd)
        let zshCmd = TerminalLauncher.zshCCommand(for: line)

        #expect(zshCmd == "/opt/homebrew/bin/zsh -c \(TerminalLauncher.shellSingleQuoted(line))")
        #expect(!zshCmd.contains("-c \""))
    }

    @Test("shellSingleQuoted prevents command substitution when evaluated by /bin/sh")
    func shellSingleQuotedEvaluatesLiterallyInPosixShell() throws {
        let sentinel = FileManager.default.temporaryDirectory
            .appendingPathComponent("forge-pwn-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: sentinel) }

        let payload = "/tmp/$(touch \(sentinel.path))/`touch \(sentinel.path)`/$HOME/a'b\"c\\d"
        let shellCmd = "VAL=\(TerminalLauncher.shellSingleQuoted(payload)); printf '%s' \"$VAL\""

        let process = Process()
        let pipe = Pipe()
        process.executableURL = URL(fileURLWithPath: "/bin/sh")
        process.arguments = ["-c", shellCmd]
        process.standardOutput = pipe
        try process.run()
        process.waitUntilExit()

        let output = String(data: pipe.fileHandleForReading.readDataToEndOfFile(), encoding: .utf8)
        #expect(process.terminationStatus == 0)
        #expect(output == payload)
        #expect(!FileManager.default.fileExists(atPath: sentinel.path))
    }
}
