// Optional, on-device transcription for review_sound.py. Only use installed assets.
import AVFAudio
import Foundation
import Speech

func fail(_ message: String) -> Never {
    FileHandle.standardError.write(Data((message + "\n").utf8))
    exit(1)
}

guard CommandLine.arguments.count == 3 else { fail("Expected a WAV path and locale.") }
if #available(macOS 26.0, *) {
    Task {
        do {
            let locale = Locale(identifier: CommandLine.arguments[2])
            let transcriber = SpeechTranscriber(locale: locale, preset: .transcription)
            let requested = locale.identifier.replacingOccurrences(of: "-", with: "_").lowercased()
            let installed = await SpeechTranscriber.installedLocales
            guard installed.contains(where: {
                $0.identifier.replacingOccurrences(of: "-", with: "_").lowercased() == requested
            }) else {
                fail("No installed speech model for this locale. Use --transcript or --asr-audio.")
            }
            let file = try AVAudioFile(forReading: URL(fileURLWithPath: CommandLine.arguments[1]))
            let analyzer = try await SpeechAnalyzer(inputAudioFile: file,
                modules: [transcriber], finishAfterFile: true)
            defer { withExtendedLifetime(analyzer) {} }
            var rows: [Int: (Double, Double, String)] = [:]
            for try await result in transcriber.results {
                let start = result.range.start.seconds
                let end = result.range.end.seconds
                let text = String(result.text.characters).split(whereSeparator: { $0.isWhitespace }).joined(separator: " ")
                if start.isFinite && end.isFinite && end > start && !text.isEmpty {
                    rows[Int((start * 1000).rounded())] = (start, end, text)
                }
            }
            for (a, b, text) in rows.values.sorted(by: { $0.0 < $1.0 }) {
                print("\(a)\t\(b)\t\(text)")
            }
            exit(0)
        } catch { fail(String(describing: error)) }
    }
    dispatchMain()
} else { fail("On-device transcription requires macOS 26+.") }
