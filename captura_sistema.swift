// Captura el AUDIO DEL SISTEMA (lo que suena en el Mac: la llamada, el vídeo)
// con ScreenCaptureKit y lo escribe en stdout como PCM s16le mono 16 kHz.
//
// No toca los dispositivos de audio: los AirPods siguen funcionando normal.
// No captura el micrófono: tu voz no entra.
//
// Compilar:  swiftc -O -o captura_sistema captura_sistema.swift
// Permiso:   la primera vez macOS pide "Grabación de pantalla" para la app que lo lanza.

import AVFoundation
import CoreMedia
import Foundation
import ScreenCaptureKit

let SR = 16000.0

final class Salida: NSObject, SCStreamOutput, SCStreamDelegate {
    private let fh = FileHandle.standardOutput

    func stream(_ stream: SCStream, didOutputSampleBuffer sb: CMSampleBuffer,
                of type: SCStreamOutputType) {
        guard type == .audio, CMSampleBufferDataIsReady(sb) else { return }
        do {
            try sb.withAudioBufferList { abl, _ in
                guard let buf = abl.first, let raw = buf.mData else { return }
                let n = Int(buf.mDataByteSize) / MemoryLayout<Float>.size
                guard n > 0 else { return }
                let f = raw.bindMemory(to: Float.self, capacity: n)
                var pcm = [Int16]()
                pcm.reserveCapacity(n)
                for i in 0..<n {
                    let v = max(-1.0, min(1.0, f[i]))
                    pcm.append(Int16(v * 32767.0))
                }
                pcm.withUnsafeBufferPointer { p in
                    fh.write(Data(buffer: p))
                }
            }
        } catch {
            FileHandle.standardError.write(Data("error de buffer: \(error)\n".utf8))
        }
    }

    func stream(_ stream: SCStream, didStopWithError error: Error) {
        FileHandle.standardError.write(Data("stream detenido: \(error)\n".utf8))
        exit(3)
    }
}

@main
struct Principal {
    static func main() async {
        do {
            let contenido = try await SCShareableContent.excludingDesktopWindows(
                false, onScreenWindowsOnly: false)
            guard let pantalla = contenido.displays.first else {
                FileHandle.standardError.write(Data("sin pantallas disponibles\n".utf8))
                exit(2)
            }

            let filtro = SCContentFilter(display: pantalla, excludingWindows: [])
            let cfg = SCStreamConfiguration()
            cfg.capturesAudio = true
            cfg.sampleRate = Int(SR)
            cfg.channelCount = 1
            cfg.excludesCurrentProcessAudio = true
            // vídeo al mínimo: solo interesa el audio
            cfg.width = 2
            cfg.height = 2
            cfg.minimumFrameInterval = CMTime(value: 1, timescale: 1)
            cfg.queueDepth = 5

            let salida = Salida()
            let stream = SCStream(filter: filtro, configuration: cfg, delegate: salida)
            let cola = DispatchQueue(label: "apuntador.audio", qos: .userInitiated)
            try stream.addStreamOutput(salida, type: .audio, sampleHandlerQueue: cola)
            try await stream.startCapture()

            FileHandle.standardError.write(Data("capturando audio del sistema a \(Int(SR)) Hz\n".utf8))
            while true {
                try await Task.sleep(nanoseconds: 1_000_000_000)
            }
        } catch {
            FileHandle.standardError.write(Data("fallo al iniciar la captura: \(error)\n".utf8))
            exit(1)
        }
    }
}
