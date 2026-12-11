// diar_stdin: liest rohes 16-kHz-Mono-PCM (s16le oder f32le) von stdin bis EOF,
// trennt Sprecher rein offline im Arbeitsspeicher (FluidAudio VBx-Offline / CoreML,
// CC-BY-4.0-Gewichte) und schreibt Segmente als JSON auf stdout.
// Schreibt keine Tondatei und fuehrt keinerlei Netzwerkzugriffe aus.
import CoreML
import FluidAudio
import Foundation

func arg(_ name: String, _ standard: String) -> String {
    let a = CommandLine.arguments
    if let i = a.firstIndex(of: name), i + 1 < a.count { return a[i + 1] }
    return standard
}

func fehler(_ text: String) -> Never {
    FileHandle.standardError.write((text + "\n").data(using: .utf8)!)
    exit(2)
}

// Harte Offline-Sperre vor jedem FluidAudio-Aufruf: verhindert technisch jeden
// Netzabruf und jeden automatischen Nachladeversuch bei fehlenden Gewichten.
ModelHub.offlineMode = true

let modus = arg("--modus", "offline")
if modus != "offline" {
    fehler("Nur --modus offline wird unterstuetzt")
}

let format = arg("--format", "s16")  // s16 | f32
if format != "s16" && format != "f32" {
    fehler("Ungueltiges --format (erwartet s16 oder f32)")
}

let sprecher = max(0, Int(arg("--sprecher", "0")) ?? 0)  // 0 = automatisch
let wiederholen = max(1, Int(arg("--wiederholen", "1")) ?? 1)
let modellPfad = arg("--modelle", "")
if modellPfad.isEmpty {
    fehler("--modelle fehlt (lokaler Ordner mit speaker-diarization/)")
}
let modellOrdner = URL(fileURLWithPath: modellPfad, isDirectory: true)
if !FileManager.default.fileExists(atPath: modellOrdner.path) {
    fehler("Modellordner nicht gefunden: \(modellOrdner.path)")
}

let rechenwerk: MLComputeUnits = {
    switch arg("--rechenwerk", "all") {
    case "cpu": return .cpuOnly
    case "ane": return .cpuAndNeuralEngine
    case "gpu": return .cpuAndGPU
    default: return .all
    }
}()

// 1) stdin vollstaendig in den RAM lesen (keine Tondatei auf Platte)
let t0 = Date()
let roh = FileHandle.standardInput.readDataToEndOfFile()
var proben: [Float]
if format == "s16" {
    proben = roh.withUnsafeBytes { p in p.bindMemory(to: Int16.self).map { Float($0) / 32768.0 } }
} else {
    proben = roh.withUnsafeBytes { p in Array(p.bindMemory(to: Float.self)) }
}
let lesen = Date().timeIntervalSince(t0)
if proben.isEmpty { fehler("Kein Ton auf stdin") }
let dauer = Double(proben.count) / 16000.0

struct Seg: Encodable { let start: Double; let end: Double; let speaker: String }
var laeufe: [[String: Double]] = []
var segmente: [Seg] = []
let mlconf = MLModelConfiguration()
mlconf.computeUnits = rechenwerk

do {
    let tl = Date()
    var conf = OfflineDiarizerConfig.default
    if sprecher > 0 { conf = conf.withSpeakers(exactly: sprecher) }
    let manager = OfflineDiarizerManager(config: conf)
    let models = try await OfflineDiarizerModels.load(from: modellOrdner, configuration: mlconf)
    manager.initialize(models: models)
    let laden = Date().timeIntervalSince(tl)
    for _ in 0..<wiederholen {
        let tp = Date()
        let r = try await manager.process(audio: proben)
        laeufe.append(["laden_s": laden, "rechnen_s": Date().timeIntervalSince(tp)])
        if laeufe.count == 1 {
            segmente = r.segments.map {
                Seg(start: Double($0.startTimeSeconds),
                    end: Double($0.endTimeSeconds),
                    speaker: $0.speakerId)
            }
        }
    }
} catch {
    fehler("Diarization fehlgeschlagen: \(error)")
}
proben.removeAll()

struct Ausgabe: Encodable {
    let modus: String
    let dauer_s: Double
    let lesen_s: Double
    let laeufe: [[String: Double]]
    let segments: [Seg]
}

let enc = JSONEncoder()
enc.outputFormatting = [.sortedKeys]
let out = try! enc.encode(
    Ausgabe(modus: modus, dauer_s: dauer, lesen_s: lesen,
            laeufe: laeufe, segments: segmente.sorted { $0.start < $1.start })
)
FileHandle.standardOutput.write(out)
FileHandle.standardOutput.write("\n".data(using: .utf8)!)
