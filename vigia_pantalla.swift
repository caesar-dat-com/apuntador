// Vigía de pantalla del Apuntador: mira lo que se ve en el Mac y saca el TEXTO
// con Vision (OCR nativo). No graba nada en disco; solo escribe JSON por stdout.
//
// Dos modos:
//   vigia_pantalla --imagen foto.png        -> OCR de un archivo y salir (no pide permisos)
//   vigia_pantalla [--intervalo 1.5] ...    -> bucle: captura la pantalla y OCR cada N s
//
// Opciones: --intervalo S  --ancho PX  --alto-min F  --preciso  --pantalla IDX
// Salida (una línea JSON por lectura):
//   {"t":169..,"ms_cap":120,"ms_ocr":180,"n":14,"lineas":["...","..."]}
//
// Compilar:  swiftc -O -parse-as-library -o vigia_pantalla vigia_pantalla.swift
// Permiso:   «Grabación de pantalla» para el bundle que lo contiene.

import CoreGraphics
import Foundation
import ImageIO
import ScreenCaptureKit
import Vision

// --- opciones de línea de órdenes -----------------------------------------
func opcion(_ nombre: String, _ pordefecto: String) -> String {
    let a = CommandLine.arguments
    if let i = a.firstIndex(of: nombre), i + 1 < a.count { return a[i + 1] }
    return pordefecto
}

func bandera(_ nombre: String) -> Bool { CommandLine.arguments.contains(nombre) }

let INTERVALO = Double(opcion("--intervalo", "1.5")) ?? 1.5
let ANCHO = Int(opcion("--ancho", "1400")) ?? 1400
let ALTO_MIN = Float(opcion("--alto-min", "0.012")) ?? 0.012
let PRECISO = bandera("--preciso")
let IDX_PANTALLA = Int(opcion("--pantalla", "0")) ?? 0
let GUARDAR = opcion("--guardar-frame", "")
let SALIDA = opcion("--salida", "")
let UNA_VEZ = bandera("--una-vez")

let err = FileHandle.standardError
func avisa(_ s: String) { err.write(Data((s + "\n").utf8)) }

// --- OCR -------------------------------------------------------------------
/// Devuelve las líneas de texto que Vision reconoce en la imagen.
func reconocer(_ img: CGImage) -> [String] {
    let req = VNRecognizeTextRequest()
    req.recognitionLevel = PRECISO ? .accurate : .fast
    req.recognitionLanguages = ["es-ES", "en-US"]
    req.usesLanguageCorrection = false
    req.minimumTextHeight = ALTO_MIN
    let manejador = VNImageRequestHandler(cgImage: img, options: [:])
    do {
        try manejador.perform([req])
    } catch {
        avisa("error de OCR: \(error)")
        return []
    }
    return (req.results ?? []).compactMap { $0.topCandidates(1).first?.string }
}

/// Escribe una lectura como JSON de una sola línea.
func emitir(_ lineas: [String], msCap: Int, msOcr: Int) {
    let obj: [String: Any] = ["t": Date().timeIntervalSince1970,
                              "ms_cap": msCap, "ms_ocr": msOcr,
                              "n": lineas.count, "lineas": lineas]
    guard let d = try? JSONSerialization.data(withJSONObject: obj, options: []) else { return }
    FileHandle.standardOutput.write(d)
    FileHandle.standardOutput.write(Data("\n".utf8))
}

/// Escribe un fotograma en JPEG (solo si se pidio --guardar-frame).
func guardarJPEG(_ img: CGImage, _ ruta: String, calidad: Double = 0.85) {
    let url = URL(fileURLWithPath: ruta) as CFURL
    guard let dest = CGImageDestinationCreateWithURL(url, "public.jpeg" as CFString, 1, nil) else {
        avisa("no puedo crear el destino de imagen: \(ruta)")
        return
    }
    CGImageDestinationAddImage(dest, img,
        [kCGImageDestinationLossyCompressionQuality: calidad] as CFDictionary)
    if !CGImageDestinationFinalize(dest) { avisa("no puedo escribir el frame: \(ruta)") }
    else { avisa("frame guardado en \(ruta) (\(img.width)x\(img.height))") }
}

func cargarImagen(_ ruta: String) -> CGImage? {
    guard let url = URL(string: "file://" + ruta) ?? URL(string: ruta),
          let src = CGImageSourceCreateWithURL(url as CFURL, nil) else { return nil }
    return CGImageSourceCreateImageAtIndex(src, 0, nil)
}

func ahoraMs() -> Double { Date().timeIntervalSince1970 * 1000 }

@main
struct Principal {
    static func main() async {
        if !SALIDA.isEmpty {
            freopen(SALIDA, "a", stdout)
            freopen(SALIDA, "a", stderr)
            setvbuf(stdout, nil, _IOLBF, 0)
            setvbuf(stderr, nil, _IOLBF, 0)
        }
        // --- modo archivo: sirve para probar el OCR sin tocar permisos ---
        let ruta = opcion("--imagen", "")
        if !ruta.isEmpty {
            guard let img = cargarImagen(ruta) else {
                avisa("no puedo abrir la imagen: \(ruta)")
                exit(2)
            }
            let t0 = ahoraMs()
            let lineas = reconocer(img)
            emitir(lineas, msCap: 0, msOcr: Int(ahoraMs() - t0))
            exit(0)
        }

        // --- modo pantalla ---
        var filtro: SCContentFilter?
        var cfg: SCStreamConfiguration?

        func preparar() async -> Bool {
            do {
                let cont = try await SCShareableContent.excludingDesktopWindows(
                    false, onScreenWindowsOnly: false)
                let pantallas = cont.displays
                guard !pantallas.isEmpty else {
                    avisa("sin pantallas disponibles")
                    return false
                }
                let p = pantallas[min(IDX_PANTALLA, pantallas.count - 1)]
                filtro = SCContentFilter(display: p, excludingWindows: [])
                let c = SCStreamConfiguration()
                let escala = Double(ANCHO) / Double(p.width)
                c.width = ANCHO
                c.height = max(2, Int((Double(p.height) * escala).rounded()))
                c.showsCursor = false
                c.capturesAudio = false
                cfg = c
                avisa("vigía listo: pantalla \(p.width)x\(p.height) -> \(c.width)x\(c.height), "
                      + "cada \(INTERVALO)s, OCR \(PRECISO ? "preciso" : "rápido")")
                return true
            } catch {
                avisa("no puedo listar la pantalla (¿permiso de Grabación de pantalla?): \(error)")
                return false
            }
        }

        guard await preparar() else { exit(1) }

        var fallos = 0
        while true {
            let t0 = ahoraMs()
            do {
                guard let f = filtro, let c = cfg else { break }
                let img = try await SCScreenshotManager.captureImage(contentFilter: f, configuration: c)
                let t1 = ahoraMs()
                if !GUARDAR.isEmpty { guardarJPEG(img, GUARDAR) }
                let lineas = reconocer(img)
                emitir(lineas, msCap: Int(t1 - t0), msOcr: Int(ahoraMs() - t1))
                fallos = 0
                if UNA_VEZ { exit(0) }
            } catch {
                fallos += 1
                avisa("fallo de captura (\(fallos)): \(error)")
                if fallos >= 3 {
                    _ = await preparar()
                    fallos = 0
                }
                if UNA_VEZ && fallos >= 3 { exit(1) }
            }
            let resto = INTERVALO - (ahoraMs() - t0) / 1000.0
            if resto > 0 {
                try? await Task.sleep(nanoseconds: UInt64(resto * 1_000_000_000))
            }
        }
        exit(0)
    }
}
