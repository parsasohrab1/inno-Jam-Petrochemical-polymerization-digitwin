// 3D view of the heavy-duty machinery on the production line.
// Equipment geometry comes from the /equipment endpoint (position, size, kind);
// colour follows the live green/orange/red health rollup.
import { useEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";

const COLOR = { green: 0x3ddc97, orange: 0xffb54d, red: 0xff5d6c };

function makeMesh(e) {
  const h = Math.max(e.height, 0.6);
  const rad = Math.max(e.radius, 0.4);
  let geo;
  switch (e.kind) {
    case "reactor":
    case "tank_v":
    case "silo":
    case "dryer":
      geo = new THREE.CylinderGeometry(rad, rad, h, 24);
      break;
    case "tower":
      geo = new THREE.CylinderGeometry(rad * 0.8, rad, h, 20);
      break;
    case "compressor":
    case "extruder":
      geo = new THREE.BoxGeometry(rad * 2.4, h, rad * 1.8);
      break;
    case "pump":
      geo = new THREE.SphereGeometry(rad, 18, 14);
      break;
    default:
      geo = new THREE.BoxGeometry(rad * 2, h, rad * 2);
  }
  return { geo, h };
}

function labelSprite(text, status) {
  const c = document.createElement("canvas");
  c.width = 256; c.height = 64;
  const g = c.getContext("2d");
  g.fillStyle = "rgba(19,28,46,.85)";
  g.fillRect(0, 0, 256, 64);
  g.strokeStyle = "#" + COLOR[status].toString(16).padStart(6, "0");
  g.lineWidth = 3; g.strokeRect(1, 1, 254, 62);
  g.fillStyle = "#e7ecf5"; g.font = "22px Tahoma, sans-serif";
  g.textAlign = "center"; g.textBaseline = "middle";
  g.direction = "rtl";
  g.fillText(text.slice(0, 22), 128, 34);
  const tex = new THREE.CanvasTexture(c);
  const spr = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, depthTest: false }));
  spr.scale.set(6, 1.5, 1);
  return spr;
}

export default function Machinery3D({ equipment }) {
  const mount = useRef(null);
  const [selected, setSelected] = useState(null);
  const state = useRef({});

  const eqKey = useMemo(
    () => (equipment || []).map((e) => `${e.key}:${e.status}`).join(","),
    [equipment]
  );

  useEffect(() => {
    const el = mount.current;
    if (!el) return;
    const W = el.clientWidth, H = el.clientHeight;
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x0a0f1a);
    scene.fog = new THREE.Fog(0x0a0f1a, 40, 110);

    const camera = new THREE.PerspectiveCamera(50, W / H, 0.1, 500);
    camera.position.set(26, 26, 34);

    const renderer = new THREE.WebGLRenderer({ antialias: true });
    renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
    renderer.setSize(W, H);
    el.appendChild(renderer.domElement);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.target.set(2, 3, 0);
    controls.maxPolarAngle = Math.PI / 2.05;

    scene.add(new THREE.AmbientLight(0xffffff, 0.75));
    const dir = new THREE.DirectionalLight(0xffffff, 1.1);
    dir.position.set(20, 40, 20);
    scene.add(dir);

    const grid = new THREE.GridHelper(80, 40, 0x26324c, 0x1b2740);
    scene.add(grid);
    scene.add(new THREE.Mesh(
      new THREE.PlaneGeometry(80, 80),
      new THREE.MeshStandardMaterial({ color: 0x0d1526, roughness: 1 })
    ).rotateX(-Math.PI / 2));

    const raycaster = new THREE.Raycaster();
    const pointer = new THREE.Vector2();
    const pickables = [];

    (equipment || []).forEach((e) => {
      const { geo, h } = makeMesh(e);
      const mat = new THREE.MeshStandardMaterial({
        color: COLOR[e.status] ?? 0x8aa0c6, metalness: 0.3, roughness: 0.55,
      });
      const mesh = new THREE.Mesh(geo, mat);
      const [x, , z] = e.position;
      mesh.position.set(x, h / 2, z);
      mesh.userData.eq = e;
      scene.add(mesh);
      pickables.push(mesh);

      const spr = labelSprite(e.label_fa, e.status);
      spr.position.set(x, h + 2.2, z);
      scene.add(spr);

      const edges = new THREE.LineSegments(
        new THREE.EdgesGeometry(geo),
        new THREE.LineBasicMaterial({ color: 0x0a0f1a })
      );
      edges.position.copy(mesh.position);
      scene.add(edges);
    });

    function onClick(ev) {
      const rect = renderer.domElement.getBoundingClientRect();
      pointer.x = ((ev.clientX - rect.left) / rect.width) * 2 - 1;
      pointer.y = -((ev.clientY - rect.top) / rect.height) * 2 + 1;
      raycaster.setFromCamera(pointer, camera);
      const hit = raycaster.intersectObjects(pickables)[0];
      setSelected(hit ? hit.object.userData.eq : null);
    }
    renderer.domElement.addEventListener("click", onClick);

    let raf;
    const loop = () => {
      controls.update();
      renderer.render(scene, camera);
      raf = requestAnimationFrame(loop);
    };
    loop();

    const onResize = () => {
      const w = el.clientWidth, hh = el.clientHeight;
      camera.aspect = w / hh;
      camera.updateProjectionMatrix();
      renderer.setSize(w, hh);
    };
    window.addEventListener("resize", onResize);

    state.current = { renderer, scene, controls, onResize, onClick, raf };
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", onResize);
      renderer.domElement.removeEventListener("click", onClick);
      controls.dispose();
      renderer.dispose();
      el.removeChild(renderer.domElement);
    };
  }, [eqKey]); // rebuild when equipment identity/status set changes

  return (
    <div>
      <div className="scene" ref={mount} />
      <div className="legend3d">
        <span><span className="dot green" /> نرمال</span>
        <span><span className="dot orange" /> هشدار</span>
        <span><span className="dot red" /> بحرانی</span>
        <span className="muted">برای چرخش بکشید · روی تجهیز کلیک کنید</span>
      </div>
      {selected && (
        <div className="card" style={{ marginTop: 10 }}>
          <div className="row between">
            <b>{selected.label_fa}</b>
            <span className={`tag ${selected.status}`}>{selected.status}</span>
          </div>
          <div className="small muted" style={{ margin: "4px 0 8px" }}>{selected.duty_fa}</div>
          <table>
            <tbody>
              {selected.sensors.map((s) => (
                <tr key={s.key}>
                  <td>{s.label_fa}</td>
                  <td className="num">{s.value} {s.unit}</td>
                  <td style={{ width: 60 }}><span className={`tag ${s.status}`}>{s.status}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
