// swift-tools-version: 6.2
// Helfer der Mac-Sprechertrennung nach dem Termin. Liest 16-kHz-Mono-PCM
// von stdin, schreibt Segmente als JSON nach stdout; keine Tondatei.
import PackageDescription

let package = Package(
    name: "diar_stdin",
    platforms: [.macOS(.v14)],
    dependencies: [
        // FluidAudio, Apache-2.0, fester Commit ee78635
        .package(url: "https://github.com/FluidInference/FluidAudio",
                 revision: "ee78635d23d52379117554ba72358b65a0612447",
                 traits: ["Diarizer"])
    ],
    targets: [
        .executableTarget(
            name: "diar_stdin",
            dependencies: [.product(name: "FluidAudio", package: "FluidAudio")],
            path: "Sources/diar_stdin"
        )
    ]
)
