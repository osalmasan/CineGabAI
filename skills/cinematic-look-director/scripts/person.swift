// One decoded BGRA frame in, one tightly packed, single-channel mask out.
import Foundation
import Vision

let width = Int(CommandLine.arguments[1])!
let height = Int(CommandLine.arguments[2])!
let input = FileHandle.standardInput
let output = FileHandle.standardOutput
let request = VNGeneratePersonSegmentationRequest()
request.qualityLevel = .balanced
request.outputPixelFormat = kCVPixelFormatType_OneComponent8

func process(_ data: Data) throws {
    var buffer: CVPixelBuffer?
    guard CVPixelBufferCreate(nil, width, height, kCVPixelFormatType_32BGRA,
                              nil, &buffer) == kCVReturnSuccess, let pixel = buffer else { exit(1) }
    CVPixelBufferLockBaseAddress(pixel, [])
    let stride = CVPixelBufferGetBytesPerRow(pixel)
    let base = CVPixelBufferGetBaseAddress(pixel)!
    data.withUnsafeBytes { src in
        for y in 0..<height {
            memcpy(base + y * stride, src.baseAddress! + y * width * 4, width * 4)
        }
    }
    CVPixelBufferUnlockBaseAddress(pixel, [])
    try VNImageRequestHandler(cvPixelBuffer: pixel).perform([request])
    guard let mask = request.results?.first?.pixelBuffer else { exit(1) }
    CVPixelBufferLockBaseAddress(mask, .readOnly)
    defer { CVPixelBufferUnlockBaseAddress(mask, .readOnly) }
    let w = CVPixelBufferGetWidth(mask), h = CVPixelBufferGetHeight(mask)
    var result = Data("\(w) \(h)\n".utf8)
    let ptr = CVPixelBufferGetBaseAddress(mask)!.assumingMemoryBound(to: UInt8.self)
    for y in 0..<h {
        result.append(ptr + y * CVPixelBufferGetBytesPerRow(mask), count: w)
    }
    try output.write(contentsOf: result)
}

let length = width * height * 4
while true {
    var data = Data()
    while data.count < length {
        guard let bytes = try input.read(upToCount: length - data.count), !bytes.isEmpty
        else { exit(data.isEmpty ? 0 : 1) }
        data.append(bytes)
    }
    try autoreleasepool { try process(data) }
}
