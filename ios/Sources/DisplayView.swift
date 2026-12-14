import AVFoundation
import SwiftUI

final class VideoLayerView: UIView {
    override static var layerClass: AnyClass { AVSampleBufferDisplayLayer.self }
    var display: AVSampleBufferDisplayLayer { layer as! AVSampleBufferDisplayLayer }
}

struct DisplayView: UIViewRepresentable {
    let model: MonitorModel

    func makeUIView(context: Context) -> VideoLayerView {
        let view = model.video
        view.backgroundColor = .black
        view.display.videoGravity = .resizeAspect
        return view
    }

    func updateUIView(_ view: VideoLayerView, context: Context) {}
}
