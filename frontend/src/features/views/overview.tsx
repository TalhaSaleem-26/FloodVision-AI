import { Status } from "../../components/components";

export default function Overview() {
  return <>
    <section className="page-heading">
      <div><p className="eyebrow">Geospatial intelligence</p><h1>Workspace overview</h1>
        <p>Explore the FloodVision research workflow for mapping surface water from satellite radar.</p></div>
      <a className="primary" href="#/research">Explore research</a>
    </section>
    <div className="overview-grid">
      <section className="surface scene-card" aria-labelledby="scene-heading">
        <div className="card-heading"><div><h2 id="scene-heading">Scene preview</h2>
          <p>Illustrative river corridor</p></div><Status>Illustration</Status></div>
        <figure className="map-frame">
          <img src="./scene.webp" alt="Illustrative overhead view of a winding river crossing an agricultural floodplain"
            width={1536} height={1024} fetchPriority="high" />
          <span className="map-grid" aria-hidden="true"></span>
          <figcaption>Illustrative imagery</figcaption>
        </figure>
      </section>
      <section className="surface capability-card" aria-labelledby="capability-heading">
        <div className="card-heading"><div><h2 id="capability-heading">Workspace capabilities</h2>
          <p>Available in this frontend preview</p></div></div>
        <ul className="capabilities">
          <li><div><strong>Research overview</strong><p>Model, inputs, and evaluation context.</p></div>
            <Status tone="success">Available</Status></li>
          <li><div><strong>Analysis Studio</strong><p>Upload and analyze satellite scenes.</p></div>
            <Status>Planned</Status></li>
          <li><div><strong>GIS Explorer</strong><p>Inspect geospatial analysis layers.</p></div>
            <Status>Planned</Status></li>
        </ul>
      </section>
    </div>
    <section className="research-strip surface">
      <div><h2>About the predictions</h2><p>FloodVision estimates surface water, including permanent water. Confirming newly flooded areas requires separate temporal or contextual evidence.</p></div>
      <a href="#/research">Read the model overview</a>
    </section>
  </>;
}
