import Foundation
@main struct Test {
    static func main() {
        let activity=ScanActivity()
        precondition(!activity.active)
        activity.setScanning(true)
        activity.setScanning(true)
        precondition(activity.active)
        if CommandLine.arguments.contains("--power-test"){sleep(3)}
        activity.setScanning(false)
        activity.setScanning(false)
        precondition(!activity.active)
        if CommandLine.arguments.contains("--power-test"){sleep(3)}
        print("PASS: scan activity starts once and releases")
        var meter=Receiver()
        var bytes=Data([76,0,2,21]+Array(repeating:0,count:16)+[0,30,0,26,197])
        precondition(Receiver.target(bytes))
        for i in [0,1,2,3,20,21,22,23] {
            var other=bytes;other[i]^=1
            precondition(!Receiver.target(other))
        }
        bytes.removeLast()
        precondition(!Receiver.target(bytes))
        precondition(meter.level(0)==0)
        for k in 0...100 {meter.receive(-36,at:Double(k)/40)}
        precondition(meter.level(2.5)==13)
        for k in 101...240 {meter.receive(-74,at:Double(k)/40)}
        precondition(meter.level(6)==6)
        precondition(meter.level(10)==0)
        meter.receive(-34,at:12)
        precondition(meter.level(12)==13)
        print("PASS: native packet, loss, re-acquisition and scale")
    }
}
