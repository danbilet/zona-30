import AppKit
// Miniature of the detector face, with the on-board birthday glyph.
let dir=URL(fileURLWithPath:CommandLine.arguments[1])
for size in [16,32,128,256,512] {
    for zoom in [1,2] {
        let n=size*zoom
        let image=NSBitmapImageRep(bitmapDataPlanes:nil,pixelsWide:n,pixelsHigh:n,bitsPerSample:8,samplesPerPixel:4,hasAlpha:true,isPlanar:false,colorSpaceName:.deviceRGB,bytesPerRow:0,bitsPerPixel:0)!
        let context=NSGraphicsContext(bitmapImageRep:image)!
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current=context
        let scale=CGFloat(n)/100
        context.cgContext.scaleBy(x:scale,y:scale)
        NSColor(srgbRed:0.09,green:0.15,blue:0.12,alpha:1).setFill()
        NSBezierPath(roundedRect:NSRect(x:5,y:5,width:90,height:90),xRadius:21,yRadius:21).fill()
        let rows=[0,119,81,87,81,119,0]
        for y in 0..<7 {for x in 0..<7 {
            let on = rows[y] & (1<<x) != 0
            NSColor(srgbRed:1,green:0.68,blue:0.22,alpha:on ? 1:0.14).setFill()
            NSBezierPath(ovalIn:NSRect(x:16+x*10,y:16+y*10,width:8,height:8)).fill()
        }}
        context.flushGraphics()
        NSGraphicsContext.restoreGraphicsState()
        let path=dir.appendingPathComponent("icon_\(size)x\(size)"+(zoom==1 ? "":"@2x")+".png")
        try image.representation(using:.png,properties:[:])!.write(to:path)
    }
}
