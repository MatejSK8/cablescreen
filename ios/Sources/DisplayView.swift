import AVFoundation
import SwiftUI

/// Shows the picture and reports the Pencil and fingers on it.
final class VideoLayerView: UIView, UIPencilInteractionDelegate {
    override static var layerClass: AnyClass { AVSampleBufferDisplayLayer.self }
    var display: AVSampleBufferDisplayLayer { layer as! AVSampleBufferDisplayLayer }

    var videoSize = CGSize.zero
    var send: (Data) -> Void = { _ in }

    private var fingers: [UITouch: UInt8] = [:]
    private var penDown = false
    private var penHovering = false

    override init(frame: CGRect) {
        super.init(frame: frame)
        isMultipleTouchEnabled = true
        let hover = UIHoverGestureRecognizer(target: self, action: #selector(hovered))
        hover.allowedTouchTypes = [NSNumber(value: UITouch.TouchType.pencil.rawValue)]
        addGestureRecognizer(hover)
        let pencil = UIPencilInteraction()
        pencil.delegate = self
        addInteraction(pencil)
    }

    required init?(coder: NSCoder) { fatalError("not used") }

    override func touchesBegan(_ touches: Set<UITouch>, with event: UIEvent?) {
        for touch in touches {
            if touch.type == .pencil {
                releaseFingers()
                penDown = true
                sendPen(1, touch)
            } else if !penDown && !penHovering, // a resting palm must not click
                      let finger = (0..<10).map(UInt8.init).first(where: { !fingers.values.contains($0) }),
                      let point = point(touch) {
                fingers[touch] = finger
                send(InputMessage.touch(0, finger: finger, at: point))
            }
        }
    }

    override func touchesMoved(_ touches: Set<UITouch>, with event: UIEvent?) {
        for touch in touches {
            if touch.type == .pencil {
                // All the samples since the last event, so that strokes stay round.
                for sample in event?.coalescedTouches(for: touch) ?? [touch] { sendPen(2, sample) }
            } else if let finger = fingers[touch], let point = point(touch) {
                send(InputMessage.touch(1, finger: finger, at: point))
            }
        }
    }

    override func touchesEnded(_ touches: Set<UITouch>, with event: UIEvent?) {
        for touch in touches {
            if touch.type == .pencil {
                penDown = false
                sendPen(3, touch)
                sendPen(4, touch) // out of range; hovering brings it back
            } else if let finger = fingers.removeValue(forKey: touch) {
                send(InputMessage.touch(2, finger: finger, at: point(touch) ?? .zero))
            }
        }
    }

    override func touchesCancelled(_ touches: Set<UITouch>, with event: UIEvent?) {
        touchesEnded(touches, with: event)
    }

    @objc private func hovered(_ hover: UIHoverGestureRecognizer) {
        guard !penDown, let point = InputMessage.normalize(hover.location(in: self), video: videoSize, in: bounds)
        else { return }
        penHovering = hover.state == .began || hover.state == .changed
        if penHovering { releaseFingers() }
        var altitude = CGFloat.pi / 2, azimuth: CGFloat = 0
        if #available(iOS 16.4, *) {
            altitude = hover.altitudeAngle
            azimuth = hover.azimuthAngle(in: self)
        }
        send(InputMessage.pen(penHovering ? 0 : 4, at: point, pressure: 0, altitude: altitude, azimuth: azimuth))
    }

    @available(iOS 17.5, *)
    func pencilInteraction(_ interaction: UIPencilInteraction, didReceiveSqueeze squeeze: UIPencilInteraction.Squeeze) {
        switch squeeze.phase {
        case .began: send(InputMessage.squeeze(true))
        case .ended, .cancelled: send(InputMessage.squeeze(false))
        default: break
        }
    }

    private func point(_ touch: UITouch) -> CGPoint? {
        InputMessage.normalize(touch.preciseLocation(in: self), video: videoSize, in: bounds)
    }

    private func sendPen(_ phase: UInt8, _ touch: UITouch) {
        guard let point = point(touch) else { return }
        let pressure = touch.maximumPossibleForce > 0 ? touch.force / touch.maximumPossibleForce : 0
        send(InputMessage.pen(phase, at: point, pressure: pressure, altitude: touch.altitudeAngle,
                              azimuth: touch.azimuthAngle(in: self)))
    }

    private func releaseFingers() {
        for (touch, finger) in fingers { send(InputMessage.touch(2, finger: finger, at: point(touch) ?? .zero)) }
        fingers = [:]
    }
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
