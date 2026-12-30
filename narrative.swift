import Foundation
import Vision

var labels = [[String]]()
for path in CommandLine.arguments.dropFirst() {
    try autoreleasepool {
        let request = VNClassifyImageRequest()
        try VNImageRequestHandler(url: URL(fileURLWithPath: path), options: [:]).perform([request])
        labels.append((request.results ?? []).prefix(20).filter { $0.confidence >= 0.25 }.map { $0.identifier })
    }
}
FileHandle.standardOutput.write(try JSONSerialization.data(withJSONObject: labels))
