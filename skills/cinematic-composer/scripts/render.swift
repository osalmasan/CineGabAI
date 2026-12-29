// Render a compiled score as one dry stereo Float32 WAV per program on macOS.
import AVFoundation
import Foundation

struct Score: Decodable { let samples: Int; let events: [[Int]] }
guard CommandLine.arguments.count == 3 else { fatalError("Usage: render events.json new-directory") }
let score = try JSONDecoder().decode(Score.self, from: Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[1])))
let dest = URL(fileURLWithPath: CommandLine.arguments[2], isDirectory: true)
try FileManager.default.createDirectory(at: dest, withIntermediateDirectories: false)
let bank = URL(fileURLWithPath: "/System/Library/Components/CoreAudio.component/Contents/Resources/gs_instruments.dls")
let format = AVAudioFormat(standardFormatWithSampleRate: 48000, channels: 2)!
func render(_ program: Int) throws {
    let engine = AVAudioEngine()
    let inst = AVAudioUnitSampler()
    engine.attach(inst)
    engine.connect(inst, to: engine.mainMixerNode, format: format)
    try inst.loadSoundBankInstrument(at: bank, program: UInt8(program), bankMSB: 121, bankLSB: 0)
    try engine.enableManualRenderingMode(.offline, format: format, maximumFrameCount: 4096)
    let buf = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: 4096)!
    var settings = format.settings
    settings[AVLinearPCMIsNonInterleaved] = false
    let file = try AVAudioFile(forWriting: dest.appendingPathComponent("\(program).wav"), settings: settings)
    try engine.start()
    defer { engine.stop() }
    var position = 0
    func advance(_ to: Int) throws {
        precondition(position <= to && to <= score.samples)
        var retries = 0
        while position < to {
            let n = AVAudioFrameCount(min(4096,to-position))
            let status = try engine.renderOffline(n, to: buf)
            if status == .cannotDoInCurrentContext && retries < 8 { retries += 1; continue }
            guard status == .success && buf.frameLength == n else { throw NSError(domain:"OfflineRender",code:1) }
            try file.write(from:buf)
            position += Int(n)
        }
    }
    for e in score.events where e[1] == program {
        try advance(e[0])
        if e[3] == 0 { inst.stopNote(UInt8(e[2]),onChannel:0) }
        else { inst.startNote(UInt8(e[2]),withVelocity:UInt8(e[3]),onChannel:0) }
    }
    try advance(score.samples)
}
for p in Set(score.events.map { $0[1] }).sorted() { try render(p) }
