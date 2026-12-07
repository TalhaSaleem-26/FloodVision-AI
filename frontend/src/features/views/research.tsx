export default function Research() {
  return <section className="simple-page"><p className="eyebrow">Methodology</p><h1>Research overview</h1>
    <p>FloodVision AI segments surface water using dual-polarization Sentinel-1 SAR imagery.</p>
    <div className="surface data-panel">
      <h2>Production model</h2>
      <dl className="facts">
        <div><dt>Architecture</dt><dd>MobileNetV3-Small U-Net</dd></div>
        <div><dt>Input</dt><dd>VV and VH sar bands</dd></div>
        <div><dt>Tile size</dt><dd>512 × 512 pixels</dd></div>
        <div><dt>Threshold</dt><dd>0.5</dd></div>
        <div><dt>Validation IoU</dt><dd>83.46%</dd></div>
        <div><dt>Independent test IoU</dt><dd>51.76%</dd></div>
      </dl>
      <p>Independent testing used held-out scenes from Pakistan and Spain. These research results describe surface-water segmentation and vary across regions.</p>
    </div>
  </section>;
}
