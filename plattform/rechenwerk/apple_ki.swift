// Hilfsprogramm: reicht einen Auftrag an das eingebaute Sprachmodell des Macs (Apple Intelligence).
// Eingabe als JSON über stdin, Antwort als JSON über stdout. Nichts verlässt den Rechner.
import Foundation
import FoundationModels

func ausgeben(_ objekt: [String: Any]) {
    let daten = try! JSONSerialization.data(withJSONObject: objekt, options: [])
    FileHandle.standardOutput.write(daten)
    FileHandle.standardOutput.write("\n".data(using: .utf8)!)
}

func fehler(_ art: String, _ meldung: String) -> Never {
    ausgeben(["fehler": art, "meldung": meldung])
    exit(2)
}

func grundText(_ verfuegbarkeit: SystemLanguageModel.Availability) -> String {
    switch verfuegbarkeit {
    case .available:
        return ""
    case .unavailable(.deviceNotEligible):
        return "Dieser Mac unterstützt Apple Intelligence nicht."
    case .unavailable(.appleIntelligenceNotEnabled):
        return "Apple Intelligence ist ausgeschaltet (Systemeinstellungen → Apple Intelligence & Siri)."
    case .unavailable(.modelNotReady):
        return "Das Apple-Sprachmodell wird noch geladen. Bitte später erneut versuchen."
    case .unavailable(let grund):
        return "Apple Intelligence ist nicht verfügbar (\(grund))."
    }
}

let modell = SystemLanguageModel.default

if CommandLine.arguments.contains("--status") {
    var antwort: [String: Any] = ["verfuegbar": false, "kontext": 4096]
    if case .available = modell.availability {
        antwort["verfuegbar"] = modell.supportsLocale(Locale(identifier: "de_DE"))
        if antwort["verfuegbar"] as? Bool != true {
            antwort["grund"] = "Apple Intelligence unterstützt Deutsch auf diesem Mac nicht."
        }
    } else {
        antwort["grund"] = grundText(modell.availability)
    }
    antwort["kontext"] = modell.contextSize
    ausgeben(antwort)
    exit(0)
}

guard case .available = modell.availability else {
    fehler("nicht_verfuegbar", grundText(modell.availability))
}
let eingabe = FileHandle.standardInput.readDataToEndOfFile()
guard let anfrage = (try? JSONSerialization.jsonObject(with: eingabe)) as? [String: Any],
      let prompt = anfrage["prompt"] as? String else {
    fehler("sonst", "Anfrage ist kein gültiges JSON mit 'prompt'.")
}
let maxTokens = anfrage["max_tokens"] as? Int ?? 1500

let sitzung = LanguageModelSession(
    model: modell,
    instructions: "Du arbeitest sorgfältig, sachlich und ausschließlich auf Deutsch. "
        + "Halte dich genau an die Anweisungen im Auftrag und erfinde nichts hinzu.")
let optionen = GenerationOptions(sampling: .greedy, maximumResponseTokens: maxTokens)

do {
    let antwort = try await sitzung.respond(to: prompt, options: optionen)
    ausgeben(["response": antwort.content, "done_reason": "stop"])
} catch let e as LanguageModelSession.GenerationError {
    switch e {
    case .exceededContextWindowSize:
        fehler("kontext", "Der Text ist zu lang für das Kontextfenster der Mac-KI.")
    case .guardrailViolation:
        fehler("schutz", "Die Mac-KI hat den Inhalt aus Sicherheitsgründen abgelehnt.")
    case .unsupportedLanguageOrLocale:
        fehler("sprache", "Die Mac-KI unterstützt diese Sprache nicht.")
    default:
        fehler("sonst", "Die Mac-KI meldet: \(e.localizedDescription)")
    }
} catch {
    fehler("sonst", "Die Mac-KI meldet: \(error.localizedDescription)")
}
