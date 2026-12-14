import SwiftUI

/// Receives frames, shows them and counts how many were shown in the last second.
final class MonitorModel: ObservableObject {
    @Published var connected = false
    @Published var fps = 0

    let video = VideoLayerView()
    private let receiver = Receiver(port: 47321)
    private var decoder = H264Decoder()
    private var frames = 0
    private var timer: Timer?

    init() {
        receiver.onFrame = { [unowned self] in show($0) }
        receiver.onConnected = { [unowned self] isConnected in
            connected = isConnected
            decoder = H264Decoder()
            video.display.flushAndRemoveImage()
        }
    }

    func start() {
        receiver.start()
        timer = Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { [unowned self] _ in
            fps = frames
            frames = 0
        }
    }

    func stop() {
        timer?.invalidate()
        receiver.stop()
    }

    private func show(_ frame: Data) {
        guard let sample = decoder.sampleBuffer(from: frame) else { return }
        if video.display.status == .failed { video.display.flush() }
        video.display.enqueue(sample)
        frames += 1
    }
}

struct ContentView: View {
    @StateObject private var model = MonitorModel()
    @Environment(\.scenePhase) private var phase
    @State private var showFPS = true

    var body: some View {
        ZStack(alignment: .topTrailing) {
            Color.black
            DisplayView(model: model)
            if !model.connected {
                Text("Waiting for the computer…")
                    .font(.title2)
                    .foregroundStyle(.gray)
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
            }
            if model.connected && showFPS {
                Text("\(model.fps) fps")
                    .font(.caption.monospacedDigit())
                    .padding(6)
                    .background(.black.opacity(0.6))
                    .foregroundStyle(.white)
            }
        }
        .ignoresSafeArea()
        .onTapGesture { showFPS.toggle() }
        .statusBarHidden()
        .persistentSystemOverlays(.hidden)
        .onAppear {
            UIApplication.shared.isIdleTimerDisabled = true
            model.start()
        }
        // iOS takes the listening socket away in the background.
        .onChange(of: phase) { _, new in
            if new == .background { model.stop() }
            if new == .active { model.stop(); model.start() }
        }
    }
}

@main
struct MonitorApp: App {
    var body: some Scene {
        WindowGroup { ContentView() }
    }
}
