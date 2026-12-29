import AVFoundation
let file = URL(fileURLWithPath: CommandLine.arguments[1])
let writer = try AVAssetWriter(outputURL: file, fileType: .mov)
let input = AVAssetWriterInput(mediaType: .video, outputSettings: [
    AVVideoCodecKey: AVVideoCodecType.h264, AVVideoWidthKey: 160, AVVideoHeightKey: 96])
let adapter = AVAssetWriterInputPixelBufferAdaptor(assetWriterInput: input, sourcePixelBufferAttributes: nil)
writer.add(input)
precondition(writer.startWriting())
writer.startSession(atSourceTime: .zero)
for i in 0..<48 {
    var buf: CVPixelBuffer?
    CVPixelBufferCreate(nil,160,96,kCVPixelFormatType_32BGRA,nil,&buf)
    let b = buf!
    CVPixelBufferLockBaseAddress(b, [])
    memset(CVPixelBufferGetBaseAddress(b),Int32(i*5),CVPixelBufferGetDataSize(b))
    CVPixelBufferUnlockBaseAddress(b, [])
    while !input.isReadyForMoreMediaData { Thread.sleep(forTimeInterval: 0.01) }
    precondition(adapter.append(b,withPresentationTime: CMTime(value: Int64(i),timescale: 24)))
}
input.markAsFinished()
let done = DispatchSemaphore(value: 0)
writer.finishWriting { done.signal() }
done.wait()
precondition(writer.status == .completed)
