import Foundation
import SoundAnalysis

// Offline Apple classifier. Return only speech intervals, never content.
final class SpeechObserver: NSObject, SNResultsObserving {
    var ranges = [[Double]]()
    var failed = false
    func request(_ request: SNRequest, didProduce result: SNResult) {
        guard let r = result as? SNClassificationResult else { return }
        if r.classifications.contains(where: {
            ["speech", "conversation", "narration_monologue"].contains($0.identifier) && $0.confidence >= 0.5
        }) {
            ranges.append([r.timeRange.start.seconds, r.timeRange.end.seconds])
        }
    }
    func request(_ request: SNRequest, didFailWithError error: Error) { failed = true }
}
if #available(macOS 12, *) {
    let observer = SpeechObserver()
    let file = URL(fileURLWithPath: CommandLine.arguments[1])
    let analyzer = try SNAudioFileAnalyzer(url: file)
    let request = try SNClassifySoundRequest(classifierIdentifier: .version1)
    request.windowDuration = CMTime(seconds: 1.0, preferredTimescale: 48000)
    request.overlapFactor = 0.5
    try analyzer.add(request, withObserver: observer)
    analyzer.analyze()
    if observer.failed { exit(1) }
    FileHandle.standardOutput.write(try JSONSerialization.data(withJSONObject:observer.ranges))
} else { exit(1) }
