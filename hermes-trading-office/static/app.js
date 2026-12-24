/* Hermes 5-Agent 3D AI Trading Office — Unique Character Animations & Readable Bubbles */
(function () {
  const container = document.getElementById("scene3d");
  if (new URLSearchParams(window.location.search).get("yt") === "1") {
    document.body.classList.add("yt-mode");
  }
  const cardsGrid = document.getElementById("cardsGrid");
  const mt5Dot = document.getElementById("mt5Dot");
  const accountMeta = document.getElementById("accountMeta");
  const wibClock = document.getElementById("wibClock");
  const btnAnalyze = document.getElementById("btnAnalyze");
  const btnAutotrade = document.getElementById("btnAutotrade");

  function updateClock() {
    const now = new Date();
    const wib = new Date(now.getTime() + 7 * 3600 * 1000);
    const hh = String(wib.getUTCHours()).padStart(2, "0");
    const mm = String(wib.getUTCMinutes()).padStart(2, "0");
    const ss = String(wib.getUTCSeconds()).padStart(2, "0");
    wibClock.textContent = `${hh}:${mm}:${ss} WIB`;
  }
  setInterval(updateClock, 1000);
  updateClock();

  // --- Three.js Scene ---
  const scene = new THREE.Scene();
  scene.fog = new THREE.FogExp2(0x070b14, 0.026);

  const isCompactView = document.body.classList.contains("embed-mode") || container.clientWidth < 700;
  const camera = new THREE.PerspectiveCamera(46, container.clientWidth / container.clientHeight, 0.1, 160);
  if (isCompactView) {
    camera.position.set(0, 12.2, 22.0);
  } else {
    camera.position.set(0, 9.6, 16.5);
  }

  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setSize(container.clientWidth, container.clientHeight);
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  container.appendChild(renderer.domElement);

  const controls = new THREE.OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true;
  controls.dampingFactor = 0.07;
  controls.maxPolarAngle = Math.PI / 2 - 0.06;
  controls.minDistance = 4.5;
  controls.maxDistance = 34;
  controls.target.set(0, 1.4, -0.4);

  const ambientLight = new THREE.AmbientLight(0x60a5fa, 0.55);
  scene.add(ambientLight);
  const dirLight = new THREE.DirectionalLight(0xfff1d6, 0.95);
  dirLight.position.set(8, 16, 10);
  scene.add(dirLight);

  let lastWibDay = null;
  function applyWibDayNightTheme() {
    const wibHour = (new Date().getUTCHours() + 7) % 24;
    const isDay = wibHour >= 6 && wibHour < 18;
    if (isDay === lastWibDay) return;
    lastWibDay = isDay;
    if (isDay) {
      scene.background = new THREE.Color(0x7dd3fc);
      scene.fog.color.setHex(0xbae6fd);
      scene.fog.density = 0.014;
      ambientLight.color.setHex(0xe0f2fe);
      ambientLight.intensity = 1.15;
      dirLight.color.setHex(0xfffbeb);
      dirLight.intensity = 1.35;
    } else {
      scene.background = new THREE.Color(0x04070e);
      scene.fog.color.setHex(0x070b14);
      scene.fog.density = 0.026;
      ambientLight.color.setHex(0x60a5fa);
      ambientLight.intensity = 0.55;
      dirLight.color.setHex(0xfff1d6);
      dirLight.intensity = 0.95;
    }
  }
  applyWibDayNightTheme();

  // Warm ambient office ceiling light + cool blue monitor glow
  const centerLight = new THREE.PointLight(0xfbbf24, 1.45, 24);
  centerLight.position.set(0, 4.5, 0.2);
  scene.add(centerLight);

  const coolGlow = new THREE.PointLight(0x38bdf8, 1.1, 22);
  coolGlow.position.set(0, 2.2, -3.5);
  scene.add(coolGlow);

  // Warm Wooden Rooftop Cafe Deck
  const floor = new THREE.Mesh(
    new THREE.BoxGeometry(24, 0.4, 18),
    new THREE.MeshStandardMaterial({ color: 0x9c6644, metalness: 0.08, roughness: 0.65 })
  );
  floor.position.y = -0.2;
  scene.add(floor);

  // Multi-story Building Underneath the Rooftop
  const underBuilding = new THREE.Mesh(
    new THREE.BoxGeometry(23.6, 12.0, 17.6),
    new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.8 })
  );
  underBuilding.position.y = -6.4;
  scene.add(underBuilding);

  // Glowing windows on the building below the rooftop
  const winMat = new THREE.MeshBasicMaterial({ color: 0xfde68a });
  for (let row = 0; row < 3; row++) {
    for (let col = -4; col <= 4; col++) {
      const wFront = new THREE.Mesh(new THREE.PlaneGeometry(1.1, 1.3), winMat);
      wFront.position.set(col * 2.2, -2.4 - row * 2.8, 8.82);
      scene.add(wFront);
    }
  }

  // Rooftop Glass/Metal Railing Perimeter
  const railMat = new THREE.MeshStandardMaterial({ color: 0x334155, metalness: 0.7 });
  for (const rz of [-8.9, 8.9]) {
    const rail = new THREE.Mesh(new THREE.BoxGeometry(23.8, 0.85, 0.12), railMat);
    rail.position.set(0, 0.42, rz);
    scene.add(rail);
  }

  // Rooftop Cafe Counter Bar + Espresso Machine + Warm Lanterns
  const cafeBar = new THREE.Group();
  cafeBar.position.set(-9.6, 0, -6.2);
  const barBase = new THREE.Mesh(new THREE.BoxGeometry(3.2, 1.05, 1.1), new THREE.MeshStandardMaterial({ color: 0x78350f, roughness: 0.6 }));
  barBase.position.y = 0.52;
  const espresso = new THREE.Mesh(new THREE.BoxGeometry(0.55, 0.48, 0.45), new THREE.MeshStandardMaterial({ color: 0xe2e8f0, metalness: 0.8 }));
  espresso.position.set(-0.6, 1.28, 0);
  const menuBoard = new THREE.Mesh(new THREE.BoxGeometry(2.2, 1.1, 0.08), new THREE.MeshStandardMaterial({ color: 0x0f172a }));
  menuBoard.position.set(0, 2.2, -0.45);
  cafeBar.add(barBase, espresso, menuBoard);
  scene.add(cafeBar);

  // Warm Edison String Lights across the Rooftop Cafe
  for (let i = -4; i <= 4; i++) {
    const bulb = new THREE.Mesh(new THREE.SphereGeometry(0.11, 10, 10), new THREE.MeshBasicMaterial({ color: 0xfef08a }));
    bulb.position.set(i * 2.3, 4.6 - Math.cos(i * 0.3) * 0.35, -3.5);
    scene.add(bulb);
  }

  // Surrounding Jakarta Night City Skyline with glowing windows
  const cityGroup = new THREE.Group();
  const winColors = [0xfde68a, 0x7dd3fc, 0xfef08a, 0x38bdf8];
  const winGeo = new THREE.PlaneGeometry(0.28, 0.36);
  for (let i = 0; i < 18; i++) {
    const bw = 1.6 + (i % 3) * 0.8;
    const bh = 8.0 + ((i * 7) % 10);
    const bldgGroup = new THREE.Group();
    const bldg = new THREE.Mesh(
      new THREE.BoxGeometry(bw, bh, bw),
      new THREE.MeshStandardMaterial({ color: 0x0f172a, emissive: 0x1e3a8a, emissiveIntensity: 0.25, roughness: 0.8 })
    );
    bldgGroup.add(bldg);

    // Lit windows on front & side faces
    const rows = Math.floor(bh / 1.1);
    const cols = Math.max(2, Math.floor(bw / 0.55));
    for (let r = 0; r < rows; r++) {
      for (let c = 0; c < cols; c++) {
        if ((r * 7 + c * 3 + i) % 3 === 0) continue; // natural dark/lit pattern
        const wColor = winColors[(r + c + i) % winColors.length];
        const wMat = new THREE.MeshBasicMaterial({ color: wColor });
        const wy = -bh / 2 + 0.8 + r * 1.05;
        const wx = -bw / 2 + 0.4 + c * ((bw - 0.8) / Math.max(1, cols - 1));
        const wf = new THREE.Mesh(winGeo, wMat);
        wf.position.set(wx, wy, bw / 2 + 0.01);
        bldgGroup.add(wf);
        const ws = new THREE.Mesh(winGeo, wMat);
        ws.rotation.y = Math.PI / 2;
        ws.position.set(bw / 2 + 0.01, wy, wx);
        bldgGroup.add(ws);
      }
    }

    const ang = -Math.PI * 0.85 + (i / 17) * Math.PI * 0.7;
    bldgGroup.position.set(Math.sin(ang) * 19.5, bh / 2 - 8.5, -Math.cos(ang) * 16.5);
    cityGroup.add(bldgGroup);

    // Mirror / add companion skyscrapers on the right side too
    if (i % 2 === 0) {
      const rBldg = bldgGroup.clone();
      rBldg.position.set(16.5 + (i % 5) * 2.2, bh / 2 - 8.5, -10.0 + (i - 8) * 1.4);
      cityGroup.add(rBldg);
    }
  }
  scene.add(cityGroup);

  // Back Scenery: Ocean & Mountain Range behind the office
  const ocean = new THREE.Mesh(
    new THREE.PlaneGeometry(140, 60),
    new THREE.MeshStandardMaterial({ color: 0x0369a1, roughness: 0.25, metalness: 0.6 })
  );
  ocean.rotation.x = -Math.PI / 2;
  ocean.position.set(0, -8.4, -46);
  scene.add(ocean);

  const mtnMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.9 });
  [[-36, 12, -58], [-16, 16, -62], [8, 14, -60], [32, 11, -56]].forEach(([mx, mh, mz]) => {
    const mtn = new THREE.Mesh(new THREE.ConeGeometry(mh * 1.15, mh, 6), mtnMat);
    mtn.position.set(mx, mh / 2 - 8.4, mz);
    scene.add(mtn);
  });

  // --- Interior Decor, Ornaments & Animated Greenery (60 FPS lightweight) ---
  const swayPlants = [];
  const leafMat1 = new THREE.MeshStandardMaterial({ color: 0x10b981, roughness: 0.65 });
  const leafMat2 = new THREE.MeshStandardMaterial({ color: 0x059669, roughness: 0.65 });
  const potMat = new THREE.MeshStandardMaterial({ color: 0xe2e8f0, roughness: 0.4 });

  // 1. Large Corner Indoor Plants (Monstera / Fiddle Leaf Fig) at 4 outermost corners
  const cornerPlantSpots = [[-8.5, -6.2], [8.5, -6.2], [-8.5, 6.2], [8.5, 6.2]];
  cornerPlantSpots.forEach(([px, pz]) => {
    const g = new THREE.Group();
    g.position.set(px, 0, pz);
    const pot = new THREE.Mesh(new THREE.CylinderGeometry(0.38, 0.28, 0.65, 14), potMat);
    pot.position.y = 0.325;
    g.add(pot);
    const foliage = new THREE.Group();
    foliage.position.y = 0.65;
    for (let k = 0; k < 6; k++) {
      const a = (k / 6) * Math.PI * 2;
      const leaf = new THREE.Mesh(new THREE.SphereGeometry(0.28, 10, 8), k % 2 === 0 ? leafMat1 : leafMat2);
      leaf.scale.set(1.2, 0.35, 0.75);
      leaf.position.set(Math.cos(a) * 0.28, 0.35 + (k % 3) * 0.22, Math.sin(a) * 0.28);
      leaf.rotation.y = a;
      leaf.rotation.z = 0.35;
      foliage.add(leaf);
    }
    g.add(foliage);
    swayPlants.push(foliage);
    scene.add(g);
  });

  // 2. Small Desk Succulents & Hanging Pothos
  [[-6.8, 0.72, -3.2], [6.8, 0.72, -3.2]].forEach(([sx, sy, sz]) => {
    const sg = new THREE.Group();
    sg.position.set(sx, sy, sz);
    const sPot = new THREE.Mesh(new THREE.CylinderGeometry(0.11, 0.08, 0.14, 10), potMat);
    sg.add(sPot);
    const sLeaf = new THREE.Mesh(new THREE.DodecahedronGeometry(0.11, 0), leafMat1);
    sLeaf.position.y = 0.12;
    sg.add(sLeaf);
    swayPlants.push(sLeaf);
    scene.add(sg);
  });

  // 3. Minimalist Center Rug (separating agent work zone)
  const centerRug = new THREE.Mesh(
    new THREE.PlaneGeometry(7.2, 5.2),
    new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.95 })
  );
  centerRug.rotation.x = -Math.PI / 2;
  centerRug.position.set(0, 0.015, 0.2);
  scene.add(centerRug);

  // 4. Multi-Timezone Digital Wall Clock (NY, LDN, TYO, JKT) on Back Wall
  const clockCanvas = document.createElement('canvas');
  clockCanvas.width = 512; clockCanvas.height = 128;
  const cCtx = clockCanvas.getContext('2d');
  cCtx.fillStyle = '#090d16'; cCtx.fillRect(0, 0, 512, 128);
  cCtx.strokeStyle = '#38bdf8'; cCtx.lineWidth = 4; cCtx.strokeRect(4, 4, 504, 120);
  cCtx.fillStyle = '#38bdf8'; cCtx.font = 'bold 20px monospace';
  cCtx.fillText('NY 08:30   LDN 13:30   TYO 21:30   JKT 19:30', 22, 72);
  const wallClock = new THREE.Mesh(
    new THREE.PlaneGeometry(4.2, 1.05),
    new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(clockCanvas) })
  );
  wallClock.position.set(0, 3.6, -6.92);
  scene.add(wallClock);

  // 5. Framed Market Posters + Ambient LED Strip
  [-4.2, 4.2].forEach((px, idx) => {
    const poster = new THREE.Mesh(
      new THREE.BoxGeometry(1.5, 1.1, 0.06),
      new THREE.MeshStandardMaterial({ color: idx === 0 ? 0x064e3b : 0x1e3a8a, emissive: idx === 0 ? 0x10b981 : 0x38bdf8, emissiveIntensity: 0.25 })
    );
    poster.position.set(px, 2.7, -6.92);
    scene.add(poster);
  });
  const ledStrip = new THREE.Mesh(
    new THREE.BoxGeometry(16.0, 0.06, 0.06),
    new THREE.MeshBasicMaterial({ color: 0x38bdf8 })
  );
  ledStrip.position.set(0, 4.45, -6.92);
  scene.add(ledStrip);

  // 6. Bookshelf with Miniature Globe & Trophy + Glass Whiteboard
  const decorShelf = new THREE.Mesh(new THREE.BoxGeometry(2.0, 2.2, 0.45), new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.7 }));
  decorShelf.position.set(-7.6, 1.1, -4.6);
  scene.add(decorShelf);
  const globe = new THREE.Mesh(new THREE.SphereGeometry(0.18, 12, 10), new THREE.MeshStandardMaterial({ color: 0x38bdf8, roughness: 0.4 }));
  globe.position.set(-7.9, 2.38, -4.6);
  scene.add(globe);
  const trophy = new THREE.Mesh(new THREE.ConeGeometry(0.12, 0.28, 10), new THREE.MeshStandardMaterial({ color: 0xfbbf24, metalness: 0.8, roughness: 0.2 }));
  trophy.position.set(-7.3, 2.35, -4.6);
  scene.add(trophy);

  const wbCanvas = document.createElement('canvas');
  wbCanvas.width = 256; wbCanvas.height = 160;
  const wCtx = wbCanvas.getContext('2d');
  wCtx.fillStyle = 'rgba(226,232,240,0.92)'; wCtx.fillRect(0, 0, 256, 160);
  wCtx.strokeStyle = '#0284c7'; wCtx.lineWidth = 3;
  wCtx.strokeRect(20, 25, 65, 35); wCtx.strokeRect(105, 25, 65, 35); wCtx.strokeRect(185, 95, 55, 35);
  wCtx.beginPath(); wCtx.moveTo(85, 42); wCtx.lineTo(105, 42); wCtx.moveTo(137, 60); wCtx.lineTo(185, 112); wCtx.stroke();
  const whiteboard = new THREE.Mesh(
    new THREE.PlaneGeometry(2.2, 1.35),
    new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(wbCanvas), transparent: true, opacity: 0.9 })
  );
  whiteboard.rotation.y = -Math.PI / 2;
  whiteboard.position.set(8.88, 2.2, -2.2);
  scene.add(whiteboard);

  // 7. Coffee Mug & Architect Desk Lamp on Side Table
  const mug = new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.07, 0.14, 10), new THREE.MeshStandardMaterial({ color: 0xf8fafc }));
  mug.position.set(-6.4, 0.72, -3.0);
  scene.add(mug);
  const deskLamp = new THREE.Mesh(new THREE.ConeGeometry(0.16, 0.22, 12), new THREE.MeshStandardMaterial({ color: 0xfbbf24, emissive: 0xfde68a, emissiveIntensity: 0.6 }));
  deskLamp.position.set(6.5, 0.95, -3.0);
  scene.add(deskLamp);

  const plantSpots = [];
  for (let i = 0; i < plantSpots.length; i++) {
    const plantGroup = new THREE.Group();
    plantGroup.position.set(plantSpots[i][0], 0, plantSpots[i][1]);

    // Pot
    const pot = new THREE.Mesh(
      new THREE.CylinderGeometry(0.4, 0.3, 0.7, 16),
      new THREE.MeshStandardMaterial({ color: i % 2 === 0 ? 0x8b5a2b : 0xe0e0e0, roughness: 0.8 })
    );
    pot.position.y = 0.35;
    plantGroup.add(pot);

    // Foliage (different types of plants)
    if (i % 3 === 0) {
      // Palm-like or leafy bush
      for (let j = 0; j < 5; j++) {
        const leaf = new THREE.Mesh(
          new THREE.SphereGeometry(0.3, 8, 8),
          new THREE.MeshStandardMaterial({ color: 0x228b22, roughness: 0.5 })
        );
        leaf.position.set(Math.sin(j) * 0.2, 0.8 + j * 0.15, Math.cos(j) * 0.2);
        leaf.scale.set(0.6, 1.2, 0.6);
        plantGroup.add(leaf);
      }
    } else if (i % 3 === 1) {
      // Round bush
      const bush = new THREE.Mesh(
        new THREE.SphereGeometry(0.6, 12, 12),
        new THREE.MeshStandardMaterial({ color: 0x006400, roughness: 0.6 })
      );
      bush.position.y = 0.9;
      plantGroup.add(bush);
    } else {
      // Tall snake plant / Sansevieria style
      for (let j = 0; j < 3; j++) {
        const blade = new THREE.Mesh(
          new THREE.BoxGeometry(0.12, 1.2, 0.04),
          new THREE.MeshStandardMaterial({ color: 0x556b2f, roughness: 0.4 })
        );
        blade.position.set((j - 1) * 0.15, 1.0, 0);
        blade.rotation.z = (j - 1) * 0.1;
        plantGroup.add(blade);
      }
    }

    scene.add(plantGroup);
  }

  const grid = new THREE.GridHelper(14, 14, 0x38bdf8, 0x172542);
  grid.scale.set(18 / 14, 1, 1);
  grid.position.y = 0.01;
  scene.add(grid);

  // --- Realistic Office Room Architecture & Decor ---
  const woodMat = new THREE.MeshStandardMaterial({ color: 0x78350f, roughness: 0.6 });

  // Panoramic office glass window panels on left & right back walls
  const glassMat = new THREE.MeshStandardMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.16, metalness: 0.8, roughness: 0.1, side: THREE.DoubleSide });
  for (const ang of [-0.95, 0.95]) {
    const winFrame = new THREE.Mesh(new THREE.BoxGeometry(3.4, 2.6, 0.12), new THREE.MeshStandardMaterial({ color: 0x0f172a, metalness: 0.6 }));
    winFrame.position.set(Math.sin(ang) * 12.6, 2.5, -Math.cos(ang) * 12.6);
    winFrame.rotation.y = -ang;
    scene.add(winFrame);
    const glass = new THREE.Mesh(new THREE.PlaneGeometry(3.1, 2.3), glassMat);
    glass.position.set(Math.sin(ang) * 12.5, 2.5, -Math.cos(ang) * 12.5);
    glass.rotation.y = -ang;
    scene.add(glass);
  }

  // Central Executive Meeting Rug & Ceiling Pendant Light
  const rug = new THREE.Mesh(
    new THREE.CylinderGeometry(3.6, 3.6, 0.02, 48),
    new THREE.MeshStandardMaterial({ color: 0x0f172a, roughness: 0.95 })
  );
  rug.position.set(0, 0.02, 0.3);
  scene.add(rug);

  const ceilingRing = new THREE.Mesh(
    new THREE.TorusGeometry(2.6, 0.06, 10, 48),
    new THREE.MeshBasicMaterial({ color: 0xe0f2fe })
  );
  ceilingRing.rotation.x = Math.PI / 2;
  ceilingRing.position.set(0, 5.4, 0.2);
  scene.add(ceilingRing);

  // Office Water Dispenser & Bookshelf Corner
  const cooler = new THREE.Group();
  cooler.position.set(-9.5, 0, -2.5);
  const coolerBody = new THREE.Mesh(new THREE.BoxGeometry(0.65, 1.35, 0.65), new THREE.MeshStandardMaterial({ color: 0xe2e8f0, roughness: 0.3 }));
  coolerBody.position.y = 0.68;
  const waterJug = new THREE.Mesh(new THREE.CylinderGeometry(0.24, 0.24, 0.55, 16), new THREE.MeshStandardMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.72 }));
  waterJug.position.y = 1.62;
  cooler.add(coolerBody, waterJug);
  scene.add(cooler);

  const shelf = new THREE.Group();
  shelf.position.set(9.5, 0, -2.5);
  const shelfFrame = new THREE.Mesh(new THREE.BoxGeometry(0.6, 2.4, 1.8), woodMat);
  shelfFrame.position.y = 1.2;
  shelf.add(shelfFrame);
  for (let b = 0; b < 4; b++) {
    const folder = new THREE.Mesh(
      new THREE.BoxGeometry(0.45, 0.35, 0.14),
      new THREE.MeshStandardMaterial({ color: [0x38bdf8, 0xfbbf24, 0xf43f5e, 0x10b981][b] })
    );
    folder.position.set(-0.12, 1.6, -0.55 + b * 0.36);
    shelf.add(folder);
  }
  scene.add(shelf);

  // 3 Large Curved Monitors along the perimeter of the circular room
  const chartCanvases = {};
  const chartTextures = {};
  const instrumentsList = ["XAUUSD", "BTCUSD", "USOIL"];
  const numCurvedMonitors = 3;

  instrumentsList.forEach((sym, idx) => {
    const canvas = document.createElement("canvas");
    canvas.width = 1024;
    canvas.height = 512;
    const ctx = canvas.getContext("2d");
    chartCanvases[sym] = {
      canvas,
      ctx,
      sym,
      candles: Array.from({ length: 24 }, (_, i) => {
        let o = 100 + Math.sin(i + idx) * 20 + (Math.random() - 0.5) * 30;
        let c = o + (Math.random() - 0.48) * 25;
        let h = Math.max(o, c) + Math.random() * 10;
        let l = Math.min(o, c) - Math.random() * 10;
        return { o, h, l, c };
      })
    };

    chartTextures[sym] = new THREE.CanvasTexture(canvas);

    // 3 Flat Monitors aligned parallel to the 3 sides of the rooftop (Left, Back, Right)
    const wallSlots = [
      { x: -11.6, y: 2.3, z: 0.0, rotY: Math.PI / 2 },
      { x: 0.0, y: 2.3, z: -8.6, rotY: 0 },
      { x: 11.6, y: 2.3, z: 0.0, rotY: -Math.PI / 2 },
    ];
    const slot = wallSlots[idx] || wallSlots[1];
    const monGroup = new THREE.Group();
    monGroup.position.set(slot.x, slot.y, slot.z);
    monGroup.rotation.y = slot.rotY;

    const bezel = new THREE.Mesh(
      new THREE.BoxGeometry(7.1, 2.65, 0.12),
      new THREE.MeshStandardMaterial({ color: 0x0f172a, metalness: 0.6, roughness: 0.3 })
    );
    const flatScreen = new THREE.Mesh(
      new THREE.PlaneGeometry(6.8, 2.4),
      new THREE.MeshBasicMaterial({ map: chartTextures[sym], side: THREE.DoubleSide })
    );
    flatScreen.position.z = 0.07;
    monGroup.add(bezel, flatScreen);
    scene.add(monGroup);
  });

  // Lounge people & standing coffee chatters hidden per user request (sofas/tables remain as decor)
  const loungeChatters = [];
  const LOUNGE_CHATS = [
    ["Kopi dulu sebelum sesi berikutnya!", "Siap, XAUUSD lagi menarik nih!", "Eh, berita USD malam ini jam berapa?"],
    ["Santai, SL+ sudah ngunci profit.", "Mantap, yang penting konsisten!", "Setuju, disiplin risk nomor satu."],
    ["Suasana rooftop malam ini adem ya.", "Iya, enak buat pantau chart.", "Pesanin es kopi susu dong satu lagi!"],
    ["BTCUSD barusan sweep liquidity tuh.", "Wah, tunggu konfirmasi M15 dulu.", "Biar @quant-tech yang validasi setupnya."],
    ["CRO ketat banget ya batas 45 order.", "Bagus dong, modal kantor jadi aman.", "Betul, yang penting winrate terjaga."],
    ["USOIL lumayan kenceng geraknya.", "Iya, spreadnya juga masih aman.", "Jangan lupa cek kalender EIA nanti."],
  ];
  const labelLayerEl = document.getElementById("labelLayer");

  [
    { side: "L", x: -9.2, z: 6.2, rotY: 0.55, sofaCol: 0x0f766e, p1Col: 0xf59e0b, p2Col: 0x38bdf8 },
    { side: "R", x: 9.2, z: 6.2, rotY: -0.55, sofaCol: 0x6d28d9, p1Col: 0xf43f5e, p2Col: 0x10b981 },
  ].forEach((cfg, lIdx) => {
    const lg = new THREE.Group();
    lg.position.set(cfg.x, 0, cfg.z);
    lg.rotation.y = cfg.rotY;
    scene.add(lg);

    const sofaMat = new THREE.MeshStandardMaterial({ color: cfg.sofaCol, roughness: 0.75 });
    const sofaBase = new THREE.Mesh(new THREE.BoxGeometry(2.2, 0.42, 0.9), sofaMat);
    sofaBase.position.set(0, 0.21, 0.55);
    const sofaBack = new THREE.Mesh(new THREE.BoxGeometry(2.2, 0.55, 0.2), sofaMat);
    sofaBack.position.set(0, 0.65, 0.92);
    lg.add(sofaBase, sofaBack);

    const tbl = new THREE.Mesh(new THREE.CylinderGeometry(0.55, 0.55, 0.08, 16), new THREE.MeshStandardMaterial({ color: 0x78350f, roughness: 0.5 }));
    tbl.position.set(0, 0.48, -0.45);
    const tblLeg = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.08, 0.48, 10), new THREE.MeshStandardMaterial({ color: 0x334155 }));
    tblLeg.position.set(0, 0.24, -0.45);
    lg.add(tbl, tblLeg);

    for (const [px, col, pIdx] of [[-0.5, cfg.p1Col, 0], [0.5, cfg.p2Col, 1]]) {
      const pg = new THREE.Group();
      pg.position.set(px, 0.42, 0.45);
      const body = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.19, 0.48, 12), new THREE.MeshStandardMaterial({ color: col, roughness: 0.6 }));
      body.position.y = 0.24;
      const head = new THREE.Mesh(new THREE.SphereGeometry(0.15, 14, 14), new THREE.MeshStandardMaterial({ color: 0xf1c27d, roughness: 0.65 }));
      head.position.y = 0.6;
      const arm = new THREE.Mesh(new THREE.CylinderGeometry(0.04, 0.04, 0.3, 8), new THREE.MeshStandardMaterial({ color: col }));
      arm.position.set(px < 0 ? 0.18 : -0.18, 0.32, -0.1);
      arm.rotation.x = -0.7;
      pg.add(body, head, arm);
      lg.add(pg);

      let bubEl = null;
      if (labelLayerEl) {
        bubEl = document.createElement("div");
        bubEl.className = "float-badge";
        bubEl.style.width = "145px";
        bubEl.style.pointerEvents = "none";
        bubEl.innerHTML = `<div class="fb-sub" style="color:#f8fafc;">${LOUNGE_CHATS[lIdx][pIdx]}</div>`;
        labelLayerEl.appendChild(bubEl);
      }
      loungeChatters.push({
        pg,
        head,
        arm,
        bubEl,
        lIdx,
        pIdx,
        worldPos: new THREE.Vector3(),
      });
    }

    // Add a 3rd standing person joining the conversation beside the table
    const standCol = cfg.side === "L" ? 0xec4899 : 0xfbbf24;
    const sg = new THREE.Group();
    sg.position.set(cfg.side === "L" ? 0.95 : -0.95, 0, -0.35);
    sg.rotation.y = cfg.side === "L" ? -0.8 : 0.8;
    const sLegs = new THREE.Mesh(new THREE.CylinderGeometry(0.12, 0.12, 0.55, 10), new THREE.MeshStandardMaterial({ color: 0x1e293b }));
    sLegs.position.y = 0.275;
    const sBody = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.18, 0.5, 12), new THREE.MeshStandardMaterial({ color: standCol, roughness: 0.6 }));
    sBody.position.y = 0.78;
    const sHead = new THREE.Mesh(new THREE.SphereGeometry(0.15, 14, 14), new THREE.MeshStandardMaterial({ color: 0xe0ac69, roughness: 0.65 }));
    sHead.position.y = 1.15;
    const sArm = new THREE.Mesh(new THREE.CylinderGeometry(0.04, 0.04, 0.32, 8), new THREE.MeshStandardMaterial({ color: standCol }));
    sArm.position.set(0.2, 0.85, -0.1);
    sArm.rotation.x = -0.8;
    sg.add(sLegs, sBody, sHead, sArm);
    lg.add(sg);

    let sBub = null;
    if (labelLayerEl) {
      sBub = document.createElement("div");
      sBub.className = "float-badge";
      sBub.style.width = "145px";
      sBub.style.pointerEvents = "none";
      sBub.innerHTML = `<div class="fb-sub" style="color:#f8fafc;">${LOUNGE_CHATS[lIdx][2]}</div>`;
      labelLayerEl.appendChild(sBub);
    }
    loungeChatters.push({
      pg: sg,
      head: sHead,
      arm: sArm,
      bubEl: sBub,
      lIdx,
      pIdx: 2,
      worldPos: new THREE.Vector3(),
      yOffset: 1.55,
    });
  });

  window.chartCanvases = chartCanvases;
  window.chartTextures = chartTextures;

  // --- 5 Specialist Agents (wider spacing to avoid bubble overlap) ---
  loungeChatters.forEach(c => { if (c.group) c.group.visible = false; if (c.bubEl) c.bubEl.style.display = "none"; });
  const AGENT_DEFS = [
    { key: "CIO", x: 0.0, z: 0.3, rotY: 0.0, color: 0x38bdf8, label: "CIO" },
    { key: "BACKTEST", x: 0.0, z: -5.5, rotY: 0.0, color: 0xec4899, label: "BACKTEST" },
    { key: "RISK", x: 4.1, z: -3.8, rotY: -0.79, color: 0xf43f5e, label: "RISK" },
    { key: "EXEC", x: 5.8, z: 0.3, rotY: -1.57, color: 0xa78bfa, label: "EXEC" },
    { key: "INSTFLOW", x: 4.1, z: 4.4, rotY: -2.36, color: 0xf97316, label: "INST FLOW" },
    { key: "FNODERIV", x: 0.0, z: 6.1, rotY: Math.PI, color: 0x06b6d4, label: "F&O" },
    { key: "PORTFOLIO", x: -4.1, z: 4.4, rotY: 2.36, color: 0x22c55e, label: "PORTFOLIO" },
    { key: "MACRO", x: -5.8, z: 0.3, rotY: 1.57, color: 0x14b8a6, label: "MACRO" },
    { key: "QUANT", x: -4.1, z: -3.8, rotY: 0.79, color: 0xfbbf24, label: "QUANT" },
  ];

  const agents3D = {};

  const CHARACTER_STYLES = {
    CIO: {
      skin: 0xf1c27d,
      hair: 0x1e293b,
      hairStyle: "parted",
      top: 0x1d4ed8,      // Royal Navy Blazer
      inner: 0xf8fafc,    // Crisp White Shirt
      tie: 0xef4444,      // Executive Red Tie
      pants: 0x1e293b,
      shoes: 0x0f172a,
      accessory: "glasses",
    },
    MACRO: {
      skin: 0xd2996c,
      hair: 0x451a03,
      hairStyle: "wavy",
      top: 0x0d9488,      // Teal/Emerald Jacket
      inner: 0xfef3c7,    // Warm Cream Turtleneck
      tie: 0x2dd4bf,      // Teal Scarf/Lanyard
      pants: 0x57534e,    // Khaki/Stone Pants
      shoes: 0x451a03,
      accessory: "scarf",
    },
    QUANT: {
      skin: 0xffdbac,
      hair: 0x0f172a,
      hairStyle: "spiky",
      top: 0xf59e0b,      // Amber Tech Hoodie
      inner: 0x1e293b,    // Dark Tech Vest
      tie: 0x38bdf8,      // Cyan Badge
      pants: 0x2563eb,    // Blue Denim
      shoes: 0xf1f5f9,    // White Sneakers
      accessory: "headset",
    },
    RISK: {
      skin: 0xe0ac69,
      hair: 0x64748b,
      hairStyle: "slick",
      top: 0xe11d48,      // Crimson CRO Suit/Vest
      inner: 0xe2e8f0,    // Light Grey Shirt
      tie: 0x0f172a,      // Dark Tie
      pants: 0x0f172a,
      shoes: 0x1e293b,
      accessory: "glasses",
    },
    EXEC: {
      skin: 0xc68642,
      hair: 0x18181b,
      hairStyle: "cap",
      top: 0x7c3aed,      // Neon Purple Bomber
      inner: 0x18181b,    // Black Tee
      tie: 0xec4899,      // Magenta Accent
      pants: 0x27272a,    // Cargo Pants
      shoes: 0xc4b5fd,    // Lavender Sneakers
      accessory: "headset",
    },
  };

  function makeLimbPivot(x, y, z, upperGeo, upperMat, lowerGeo, lowerMat, lowerY, tipGeo, tipMat, tipPos) {
    const pivot = new THREE.Group();
    pivot.position.set(x, y, z);
    const upper = new THREE.Mesh(upperGeo, upperMat);
    upper.position.y = -upperGeo.parameters.height / 2;
    pivot.add(upper);
    const lower = new THREE.Mesh(lowerGeo, lowerMat);
    lower.position.y = lowerY;
    pivot.add(lower);
    if (tipGeo && tipMat) {
      const tip = new THREE.Mesh(tipGeo, tipMat);
      tip.position.set(tipPos[0], tipPos[1], tipPos[2]);
      pivot.add(tip);
    }
    return pivot;
  }

  function buildAgentStation(def) {
    const g = new THREE.Group();
    g.position.set(def.x, 0, def.z);
    g.rotation.y = def.rotY;
    scene.add(g);

    const isCIO = def.key === "CIO";
    const padRadius = isCIO ? 2.1 : 1.75;
    const padHeight = isCIO ? 0.38 : 0.14;

    const pad = new THREE.Mesh(
      new THREE.CylinderGeometry(padRadius, padRadius + 0.15, padHeight, 32),
      new THREE.MeshStandardMaterial({ color: 0x101a30, metalness: 0.45, roughness: 0.45 })
    );
    pad.position.y = padHeight / 2;
    g.add(pad);

    const ledMat = new THREE.MeshBasicMaterial({ color: def.color });
    const ledRing = new THREE.Mesh(new THREE.TorusGeometry(padRadius, 0.035, 8, 48), ledMat);
    ledRing.rotation.x = Math.PI / 2;
    ledRing.position.y = padHeight + 0.01;
    g.add(ledRing);

    // Desk (wood top + steel legs + keyboard + coffee mug)
    const deskMat = new THREE.MeshStandardMaterial({ color: 0x78350f, metalness: 0.2, roughness: 0.55 });
    const legMat = new THREE.MeshStandardMaterial({ color: 0x334155, metalness: 0.6, roughness: 0.35 });
    const deskY = padHeight + 0.72;
    const deskW = isCIO ? 2.2 : 1.9;
    const desk = new THREE.Mesh(new THREE.BoxGeometry(deskW, 0.08, 0.85), deskMat);
    desk.position.set(0, deskY, -0.45);
    g.add(desk);

    for (const lx of [-deskW / 2 + 0.1, deskW / 2 - 0.1]) {
      const leg = new THREE.Mesh(new THREE.BoxGeometry(0.07, 0.72, 0.7), legMat);
      leg.position.set(lx, padHeight + 0.36, -0.45);
      g.add(leg);
    }

    const kb = new THREE.Mesh(new THREE.BoxGeometry(0.48, 0.025, 0.16), new THREE.MeshStandardMaterial({ color: 0x0f172a }));
    kb.position.set(0, deskY + 0.05, -0.22);
    g.add(kb);

    const mug = new THREE.Mesh(new THREE.CylinderGeometry(0.045, 0.04, 0.1, 12), new THREE.MeshStandardMaterial({ color: def.color }));
    mug.position.set(deskW / 2 - 0.24, deskY + 0.09, -0.25);
    g.add(mug);

    // Ergonomic Office Chair behind agent
    const chairMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.65 });
    const seat = new THREE.Mesh(new THREE.BoxGeometry(0.54, 0.08, 0.52), chairMat);
    seat.position.set(0, padHeight + 0.48, 0.88);
    const backRest = new THREE.Mesh(new THREE.BoxGeometry(0.5, 0.68, 0.08), chairMat);
    backRest.position.set(0, padHeight + 0.84, 1.12);
    const chairStem = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.05, 0.45, 10), legMat);
    chairStem.position.set(0, padHeight + 0.24, 0.88);
    g.add(seat, backRest, chairStem);

    // Articulated Colorful Human Character
    const st = CHARACTER_STYLES[def.key] || CHARACTER_STYLES.CIO;
    const charGroup = new THREE.Group();
    charGroup.position.set(0, padHeight, 0.42);
    g.add(charGroup);

    const skinMat = new THREE.MeshStandardMaterial({ color: st.skin, roughness: 0.65, metalness: 0.05 });
    const topMat = new THREE.MeshStandardMaterial({ color: st.top, roughness: 0.55, metalness: 0.12 });
    const innerMat = new THREE.MeshStandardMaterial({ color: st.inner, roughness: 0.6, metalness: 0.05 });
    const tieMat = new THREE.MeshStandardMaterial({ color: st.tie, roughness: 0.45, emissive: st.tie, emissiveIntensity: 0.12 });
    const pantsMat = new THREE.MeshStandardMaterial({ color: st.pants, roughness: 0.7, metalness: 0.05 });
    const shoeMat = new THREE.MeshStandardMaterial({ color: st.shoes, roughness: 0.5, metalness: 0.15 });
    const hairMat = new THREE.MeshStandardMaterial({ color: st.hair, roughness: 0.8 });

    // Legs (pivoted at hip y = 0.62)
    const thighGeo = new THREE.CylinderGeometry(0.085, 0.072, 0.32, 12);
    const shinGeo = new THREE.CylinderGeometry(0.068, 0.055, 0.28, 12);
    const shoeGeo = new THREE.BoxGeometry(0.12, 0.08, 0.2);
    const leftLeg = makeLimbPivot(-0.11, 0.62, 0, thighGeo, pantsMat, shinGeo, pantsMat, -0.44, shoeGeo, shoeMat, [0, -0.58, -0.04]);
    const rightLeg = makeLimbPivot(0.11, 0.62, 0, thighGeo, pantsMat, shinGeo, pantsMat, -0.44, shoeGeo, shoeMat, [0, -0.58, -0.04]);
    charGroup.add(leftLeg, rightLeg);

    // Upper Body Group (breathing, leaning, talking)
    const upperBody = new THREE.Group();
    upperBody.position.y = 0.62;
    charGroup.add(upperBody);

    // Torso / Jacket + Shirt V-front + Tie/Accent
    const torso = new THREE.Mesh(new THREE.CylinderGeometry(0.21, 0.17, 0.58, 16), topMat);
    torso.position.y = 0.29;
    torso.scale.set(1.08, 1, 0.74);
    upperBody.add(torso);

    const shirtFront = new THREE.Mesh(new THREE.BoxGeometry(0.14, 0.44, 0.04), innerMat);
    shirtFront.position.set(0, 0.32, -0.145);
    upperBody.add(shirtFront);

    const tieMesh = new THREE.Mesh(new THREE.BoxGeometry(0.055, 0.32, 0.03), tieMat);
    tieMesh.position.set(0, 0.29, -0.165);
    upperBody.add(tieMesh);

    if (st.accessory === "scarf") {
      const scarf = new THREE.Mesh(new THREE.TorusGeometry(0.13, 0.045, 8, 20), tieMat);
      scarf.rotation.x = Math.PI / 2;
      scarf.position.y = 0.57;
      upperBody.add(scarf);
    }

    // Neck & Head Group
    const neck = new THREE.Mesh(new THREE.CylinderGeometry(0.065, 0.075, 0.12, 12), skinMat);
    neck.position.y = 0.62;
    upperBody.add(neck);

    const head = new THREE.Group();
    head.position.y = 0.8;
    upperBody.add(head);

    const headSphere = new THREE.Mesh(new THREE.SphereGeometry(0.19, 20, 20), skinMat);
    headSphere.scale.set(0.95, 1.06, 0.96);
    head.add(headSphere);

    // Eyes & Smile
    const eyeWhiteMat = new THREE.MeshBasicMaterial({ color: 0xffffff });
    const pupilMat = new THREE.MeshBasicMaterial({ color: 0x0f172a });
    for (const ex of [-0.065, 0.065]) {
      const ew = new THREE.Mesh(new THREE.SphereGeometry(0.028, 10, 10), eyeWhiteMat);
      ew.position.set(ex, 0.02, -0.165);
      head.add(ew);
      const ep = new THREE.Mesh(new THREE.SphereGeometry(0.015, 8, 8), pupilMat);
      ep.position.set(ex, 0.02, -0.186);
      head.add(ep);
    }
    const mouth = new THREE.Mesh(new THREE.BoxGeometry(0.07, 0.016, 0.02), new THREE.MeshBasicMaterial({ color: 0x9f1239 }));
    mouth.position.set(0, -0.07, -0.17);
    head.add(mouth);

    // Hair / Cap styles
    if (st.hairStyle === "cap") {
      const capCrown = new THREE.Mesh(new THREE.SphereGeometry(0.205, 18, 12, 0, Math.PI * 2, 0, Math.PI * 0.55), topMat);
      capCrown.position.y = 0.03;
      head.add(capCrown);
      const brim = new THREE.Mesh(new THREE.BoxGeometry(0.22, 0.025, 0.14), tieMat);
      brim.position.set(0, 0.05, -0.19);
      head.add(brim);
    } else if (st.hairStyle === "spiky") {
      const hairBase = new THREE.Mesh(new THREE.SphereGeometry(0.2, 16, 12, 0, Math.PI * 2, 0, Math.PI * 0.58), hairMat);
      hairBase.position.y = 0.03;
      head.add(hairBase);
      for (let i = -2; i <= 2; i++) {
        const spike = new THREE.Mesh(new THREE.ConeGeometry(0.045, 0.12, 6), hairMat);
        spike.position.set(i * 0.05, 0.22, -0.02);
        spike.rotation.z = -i * 0.18;
        head.add(spike);
      }
    } else {
      const hairCap = new THREE.Mesh(new THREE.SphereGeometry(0.202, 18, 14, 0, Math.PI * 2, 0, Math.PI * 0.6), hairMat);
      hairCap.position.y = 0.035;
      hairCap.rotation.x = 0.12;
      head.add(hairCap);
    }

    // Status-reactive Glasses / Headset accent (keeps visorMat for RISK/EXEC live colors)
    const visorMat = new THREE.MeshBasicMaterial({ color: def.color });
    if (st.accessory === "headset") {
      const band = new THREE.Mesh(new THREE.TorusGeometry(0.21, 0.018, 8, 24, Math.PI), visorMat);
      band.position.y = 0.02;
      head.add(band);
      for (const hx of [-0.21, 0.21]) {
        const ear = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.05, 0.04, 12), visorMat);
        ear.rotation.z = Math.PI / 2;
        ear.position.set(hx, 0.01, 0);
        head.add(ear);
      }
    } else {
      const frame = new THREE.Mesh(new THREE.BoxGeometry(0.26, 0.055, 0.03), visorMat);
      frame.position.set(0, 0.02, -0.185);
      head.add(frame);
    }

    // Articulated Arms (pivoted at shoulder y = 0.54 in upperBody)
    const sleeveGeo = new THREE.CylinderGeometry(0.062, 0.055, 0.24, 10);
    const forearmGeo = new THREE.CylinderGeometry(0.048, 0.042, 0.22, 10);
    const handGeo = new THREE.SphereGeometry(0.048, 10, 10);
    const leftArm = makeLimbPivot(-0.26, 0.54, 0, sleeveGeo, topMat, forearmGeo, skinMat, -0.33, handGeo, skinMat, [0, -0.45, 0]);
    const rightArm = makeLimbPivot(0.26, 0.54, 0, sleeveGeo, topMat, forearmGeo, skinMat, -0.33, handGeo, skinMat, [0, -0.45, 0]);
    upperBody.add(leftArm, rightArm);

    // Role-specific 3D Prop
    let prop = null;
    if (def.key === "CIO") {
      // Command Halo Crown above CIO
      prop = new THREE.Mesh(new THREE.TorusGeometry(0.42, 0.03, 10, 36), new THREE.MeshBasicMaterial({ color: 0x38bdf8 }));
      prop.rotation.x = Math.PI / 2;
      prop.position.set(0, 2.05, 0.42);
      g.add(prop);
    } else if (def.key === "MACRO") {
      // Spinning 3D Globe Hologram
      prop = new THREE.Mesh(new THREE.SphereGeometry(0.36, 16, 12), new THREE.MeshBasicMaterial({ color: 0x14b8a6, wireframe: true }));
      prop.position.set(0, deskY + 0.55, -0.5);
      g.add(prop);
    } else if (def.key === "QUANT") {
      // Triple Chart Screen Wall
      prop = new THREE.Group();
      for (const sx of [-0.58, 0, 0.58]) {
        const scr = new THREE.Mesh(new THREE.BoxGeometry(0.52, 0.45, 0.04), new THREE.MeshBasicMaterial({ color: 0xfbbf24, wireframe: true }));
        scr.position.x = sx;
        prop.add(scr);
      }
      prop.position.set(0, deskY + 0.42, -0.55);
      g.add(prop);
    } else if (def.key === "RISK") {
      // Rotating Risk Shield Octahedron
      prop = new THREE.Mesh(new THREE.OctahedronGeometry(0.34, 0), new THREE.MeshBasicMaterial({ color: 0xf43f5e, wireframe: true }));
      prop.position.set(0, deskY + 0.52, -0.5);
      g.add(prop);
    } else if (def.key === "EXEC") {
      // Dual Execution Trigger Console
      prop = new THREE.Mesh(new THREE.BoxGeometry(0.95, 0.25, 0.35), new THREE.MeshBasicMaterial({ color: 0xa78bfa, wireframe: true }));
      prop.position.set(0, deskY + 0.25, -0.45);
      g.add(prop);
    }

    agents3D[def.key] = {
      def,
      group: g,
      charGroup,
      upperBody,
      head,
      leftArm,
      rightArm,
      leftLeg,
      rightLeg,
      ledMat,
      visorMat,
      prop,
      padHeight,
      anchor: new THREE.Vector3(def.x, padHeight + 2.35, def.z),
      status: "WAIT",
      baseBubble: "-",
      coordBubble: null,
    };
  }

  AGENT_DEFS.forEach(buildAgentStation);

  // --- Workflow Communication Beams & Traveling Signal Pulses ---
  const FLOW_LINKS = [
    ["MACRO", "CIO", 0x14b8a6],
    ["QUANT", "RISK", 0xfbbf24],
    ["RISK", "CIO", 0xf43f5e],
    ["CIO", "EXEC", 0xa78bfa],
  ];
  const pulses = [];

  FLOW_LINKS.forEach(([fromKey, toKey, col], idx) => {
    const p1 = new THREE.Vector3(agents3D[fromKey].def.x, 1.35, agents3D[fromKey].def.z);
    const p2 = new THREE.Vector3(agents3D[toKey].def.x, 1.35, agents3D[toKey].def.z);
    const lineGeo = new THREE.BufferGeometry().setFromPoints([p1, p2]);
    const lineMat = new THREE.LineBasicMaterial({ color: col, transparent: true, opacity: 0.4 });
    scene.add(new THREE.Line(lineGeo, lineMat));

    const orb = new THREE.Mesh(new THREE.SphereGeometry(0.11, 12, 12), new THREE.MeshBasicMaterial({ color: col }));
    scene.add(orb);
    pulses.push({ orb, p1, p2, phase: idx * 0.25 });
  });

  // --- Camera Presets ---
  const CAM_PRESETS = {
    OVERVIEW: isCompactView
      ? { pos: new THREE.Vector3(0, 12.2, 22.0), target: new THREE.Vector3(0, 1.4, -0.4) }
      : { pos: new THREE.Vector3(0, 9.6, 16.5), target: new THREE.Vector3(0, 1.4, -0.4) },
    CIO: { pos: new THREE.Vector3(0, 3.6, 5.0), target: new THREE.Vector3(0, 1.5, 0.3) },
    MACRO: { pos: new THREE.Vector3(-9.2, 3.8, 7.2), target: new THREE.Vector3(-6.8, 1.3, 3.6) },
    QUANT: { pos: new THREE.Vector3(-7.8, 3.8, -1.0), target: new THREE.Vector3(-5.4, 1.3, -4.8) },
    RISK: { pos: new THREE.Vector3(7.8, 3.8, -1.0), target: new THREE.Vector3(5.4, 1.3, -4.8) },
    EXEC: { pos: new THREE.Vector3(9.2, 3.8, 7.2), target: new THREE.Vector3(6.8, 1.3, 3.6) },
  };
  let camAnim = null;

  function focusCamera(name) {
    const preset = CAM_PRESETS[name] || CAM_PRESETS.OVERVIEW;
    camAnim = { pos: preset.pos.clone(), target: preset.target.clone() };
    document.querySelectorAll(".cam-btn").forEach(b => b.classList.toggle("active", b.dataset.cam === name));
  }
  document.querySelectorAll("[data-cam]").forEach(el => {
    el.addEventListener("click", () => focusCamera(el.dataset.cam));
  });

  const tmpVec = new THREE.Vector3();
  function updateBadgePos(key, worldVec) {
    const el = document.getElementById(`badge-${key}`);
    if (!el) return;
    if (!agents3D[key] || !agents3D[key].isInMeeting) {
      el.style.display = "none";
      return;
    }
    tmpVec.copy(worldVec).project(camera);
    if (tmpVec.z > 1) {
      el.style.display = "none";
      return;
    }
    el.style.display = "block";
    const rawX = (tmpVec.x * 0.5 + 0.5) * container.clientWidth + (agents3D[key].bubbleOffsetPx || 0);
    const rawY = (-tmpVec.y * 0.5 + 0.5) * container.clientHeight + (agents3D[key].bubbleOffsetY || 0);
    const padX = isCompactView ? 76 : 108;
    const clampedX = Math.max(padX, Math.min(container.clientWidth - padX, rawX));
    const clampedY = Math.max(58, Math.min(container.clientHeight - 44, rawY));
    el.style.left = `${clampedX}px`;
    el.style.top = `${clampedY}px`;
  }

  // --- Unique Per-Character Animation Loop + Inter-Agent Coordination ---
  const COORD_STAGES = [
    {
      from: "MACRO",
      to: "CIO",
      meetX: -1.45,
      meetZ: 1.35,
      fromMsg: "Melapor sentimen makro & berita high-impact ke @cio-manager...",
      toMsg: "Menerima briefing makro dari @macro-analyst...",
      color: 0x14b8a6,
    },
    {
      from: "QUANT",
      to: "RISK",
      meetX: 1.55,
      meetZ: -3.45,
      fromMsg: "Koordinasi setup ICT + SnD + Price Action ke @risk-manager...",
      toMsg: "Menghitung Lot 1% & validasi RR >= 1:2 dari @quant-tech...",
      color: 0xfbbf24,
    },
    {
      from: "RISK",
      to: "CIO",
      meetX: 1.45,
      meetZ: 1.35,
      fromMsg: "Melapor hasil validasi CRO & drawdown ke @cio-manager...",
      toMsg: "Evaluasi keputusan risiko dari @risk-manager...",
      color: 0xf43f5e,
    },
    {
      from: "EXEC",
      to: "CIO",
      meetX: 1.55,
      meetZ: 1.55,
      fromMsg: "Koordinasi eksekusi MT5 & proteksi SL+ 50pips dengan CIO...",
      toMsg: "Sinkronisasi perintah eksekusi ke @exec-trader...",
      color: 0xa78bfa,
    },
    {
      from: "FNODERIV",
      to: "CIO",
      meetX: 0.0,
      meetZ: 2.7,
      fromMsg: "Melapor analisa F&O, options & derivatif ke @cio-manager...",
      toMsg: "Menerima laporan F&O & derivatif dari @fno-deriv...",
      color: 0x06b6d4,
    },
    {
      from: "BACKTEST",
      to: "CIO",
      meetX: 0.0,
      meetZ: -2.1,
      fromMsg: "Melapor hasil backtest MT5 & edge pipeline ke @cio-manager...",
      toMsg: "Mengevaluasi edge statistik & postmortem dari @backtest-edge...",
      color: 0xec4899,
    },
    {
      from: "PORTFOLIO",
      to: "CIO",
      meetX: -1.45,
      meetZ: 2.35,
      fromMsg: "Cek rebalance bobot portofolio & tax-loss lots ke @cio-manager...",
      toMsg: "Menerima laporan alokasi & rebalance dari @portfolio-mgr...",
      color: 0x22c55e,
    },
    {
      from: "INSTFLOW",
      to: "CIO",
      meetX: 1.45,
      meetZ: 2.35,
      fromMsg: "Melapor aliran dana 13F institusi & Kongres ke @cio-manager...",
      toMsg: "Memadukan sinyal institutional flow dari @inst-flow...",
      color: 0xf97316,
    },
    {
      from: "QUANT",
      to: "MACRO",
      meetX: -6.8,
      meetZ: 4.8,
      fromMsg: "Istirahat sejenak di cafe, ngobrol santai soal market...",
      toMsg: "Coffee break di rooftop cafe sambil diskusi ringan...",
      color: 0x38bdf8,
    },
    {
      from: "FNODERIV",
      to: "CIO",
      meetX: 0.0,
      meetZ: 2.7,
      fromMsg: "Melapor analisa F&O, options & derivatif ke @cio-manager...",
      toMsg: "Menerima laporan F&O & derivatif dari @fno-deriv...",
      color: 0x06b6d4,
    },
    {
      from: "BACKTEST",
      to: "CIO",
      meetX: 0.0,
      meetZ: -2.1,
      fromMsg: "Melapor hasil backtest MT5 & edge pipeline ke @cio-manager...",
      toMsg: "Mengevaluasi edge statistik & postmortem dari @backtest-edge...",
      color: 0xec4899,
    },
    {
      from: "PORTFOLIO",
      to: "EXEC",
      meetX: 6.8,
      meetZ: 4.8,
      fromMsg: "Jam istirahat di sudut cafe, menyapa pengunjung lain...",
      toMsg: "Santai sejenak di lounge cafe sebelum sesi berikutnya...",
      color: 0x22c55e,
    },
  ];

  const coordRingMat = new THREE.MeshBasicMaterial({
    color: 0x38bdf8,
    side: THREE.DoubleSide,
    transparent: true,
    opacity: 0.55,
  });
  const coordRing = new THREE.Mesh(new THREE.RingGeometry(0.55, 0.85, 36), coordRingMat);
  coordRing.rotation.x = -Math.PI / 2;
  coordRing.position.set(0, 0.05, 0);
  scene.add(coordRing);

  function lerpAngle(a, b, alpha) {
    let diff = ((b - a + Math.PI) % (Math.PI * 2)) - Math.PI;
    if (diff < -Math.PI) diff += Math.PI * 2;
    return a + diff * alpha;
  }

  const clock = new THREE.Clock();
  function animate() {
    requestAnimationFrame(animate);
    const t = clock.getElapsedTime();
    if (Math.floor(t) % 10 === 0) applyWibDayNightTheme();

    // Subtle idle sway for indoor greenery
    for (let i = 0; i < swayPlants.length; i++) {
      swayPlants[i].rotation.z = Math.sin(t * 1.4 + i * 1.1) * 0.035;
    }

    // 42s full cycle: 6 stages x 7.0s (calm stroll out -> brief/coordinate -> calm stroll back)
    const stageLen = 7.0;
    const cyclePos = t % (COORD_STAGES.length * stageLen);
    const stageIdx = Math.floor(cyclePos / stageLen);
    const stageT = (cyclePos % stageLen) / stageLen; // 0..1
    const activeStage = COORD_STAGES[stageIdx];
    const isMeetingWindow = stageT >= 0.08 && stageT <= 0.70;

    coordRingMat.color.setHex(activeStage.color);
    coordRingMat.opacity = isMeetingWindow ? (0.4 + 0.2 * Math.sin(t * 3.0)) : 0.12;
    const toDef = agents3D[activeStage.to].def;
    coordRing.position.x += ((isMeetingWindow ? (activeStage.meetX + toDef.x) * 0.5 : 0) - coordRing.position.x) * 0.035;
    coordRing.position.z += ((isMeetingWindow ? (activeStage.meetZ + toDef.z) * 0.5 : 0.3) - coordRing.position.z) * 0.035;

    // Move & orient all 5 agents smoothly
    Object.keys(agents3D).forEach(k => {
      const ag = agents3D[k];
      let targetLocalX = 0;
      let targetLocalZ = 0;
      let lookWorldX = ag.def.x;
      let lookWorldZ = ag.def.z - 2.0;
      let bubbleOverride = null;

      if (isMeetingWindow && k === activeStage.from) {
        targetLocalX = activeStage.meetX - ag.def.x;
        targetLocalZ = activeStage.meetZ - ag.def.z;
        lookWorldX = toDef.x;
        lookWorldZ = toDef.z;
        bubbleOverride = activeStage.fromMsg;
      } else if (isMeetingWindow && k === activeStage.to) {
        const fromAg = agents3D[activeStage.from];
        lookWorldX = fromAg.def.x + fromAg.charGroup.position.x;
        lookWorldZ = fromAg.def.z + fromAg.charGroup.position.z;
        bubbleOverride = activeStage.toMsg;
      }

      const dxMove = targetLocalX - ag.charGroup.position.x;
      const dzMove = targetLocalZ - ag.charGroup.position.z;
      const moveDist = Math.hypot(dxMove, dzMove);
      const isWalking = moveDist > 0.08;

      ag.charGroup.position.x += dxMove * 0.012;
      ag.charGroup.position.z += dzMove * 0.012;
      ag.charGroup.position.y = isWalking ? Math.abs(Math.sin(t * 2.6)) * 0.025 : 0;

      const worldX = ag.def.x + ag.charGroup.position.x;
      const worldZ = ag.def.z + ag.charGroup.position.z;
      const faceDx = isWalking ? dxMove : (lookWorldX - worldX);
      const faceDz = isWalking ? dzMove : (lookWorldZ - worldZ);
      const desiredRotY = Math.atan2(-faceDx, -faceDz);
      ag.charGroup.rotation.y = lerpAngle(ag.charGroup.rotation.y, desiredRotY, 0.04);

      if (isWalking) {
        ag.leftLeg.rotation.x = Math.sin(t * 2.6) * 0.26;
        ag.rightLeg.rotation.x = -Math.sin(t * 2.6) * 0.26;
        ag.leftArm.rotation.x = -Math.sin(t * 2.6) * 0.2;
        ag.rightArm.rotation.x = Math.sin(t * 2.6) * 0.2;
        ag.leftArm.rotation.z = 0.06;
        ag.rightArm.rotation.z = -0.06;
        ag.upperBody.rotation.x = 0.03;
        ag.upperBody.rotation.z = Math.sin(t * 2.6) * 0.015;
      } else {
        ag.leftLeg.rotation.x *= 0.85;
        ag.rightLeg.rotation.x *= 0.85;
        ag.upperBody.rotation.x = Math.sin(t * 1.6 + ag.def.x) * 0.03;
        ag.upperBody.rotation.z = Math.sin(t * 1.1 + ag.def.z) * 0.035;
        ag.leftArm.rotation.z = 0.1 + Math.sin(t * 1.5) * 0.04;
        ag.rightArm.rotation.z = -0.1 - Math.cos(t * 1.5) * 0.04;
      }

      ag.anchor.set(worldX, ag.padHeight + 2.35 + ag.charGroup.position.y, worldZ);

      if (ag.coordBubble !== bubbleOverride) {
        ag.coordBubble = bubbleOverride;
        const bubEl = document.getElementById(`bub-${k}`);
        if (bubEl) bubEl.textContent = bubbleOverride || ag.baseBubble || "-";
      }
      ag.isWalking = isWalking;
      ag.isInMeeting = isMeetingWindow && (k === activeStage.from || k === activeStage.to);
      if (ag.isInMeeting) {
        const partnerKey = k === activeStage.from ? activeStage.to : activeStage.from;
        const partnerAg = agents3D[partnerKey];
        const partnerWorldX = partnerAg.def.x + partnerAg.charGroup.position.x;
        const spreadX = isCompactView ? 78 : 112;
        ag.bubbleOffsetPx = worldX <= partnerWorldX ? -spreadX : spreadX;
        ag.bubbleOffsetY = k === activeStage.from ? 0 : (isCompactView ? -26 : -18);
      } else {
        ag.bubbleOffsetPx = 0;
        ag.bubbleOffsetY = 0;
      }
    });

    // Role-specific desk & meeting gestures when not walking
    const cio = agents3D.CIO;
    if (!cio.isWalking) {
      if (!cio.isInMeeting) cio.charGroup.rotation.y = Math.sin(t * 0.65) * 0.45;
      cio.rightArm.rotation.x = -0.75 + Math.sin(t * (cio.isInMeeting ? 4.0 : 2.5)) * 0.35;
      cio.leftArm.rotation.x = -0.85 + Math.cos(t * 1.8) * 0.15;
    }
    if (cio.prop) cio.prop.rotation.z = t * 1.1;

    const mac = agents3D.MACRO;
    if (!mac.isWalking) {
      mac.head.rotation.y = mac.isInMeeting ? Math.sin(t * 3.0) * 0.18 : Math.sin(t * 1.4) * 0.45;
      mac.leftArm.rotation.x = -0.9 + Math.sin(t * (mac.isInMeeting ? 4.5 : 2.2)) * 0.25;
      mac.rightArm.rotation.x = mac.isInMeeting ? (-0.75 + Math.cos(t * 4.5) * 0.25) : -0.85;
    }
    if (mac.prop) mac.prop.rotation.y = t * 0.9;

    const qnt = agents3D.QUANT;
    if (!qnt.isWalking) {
      qnt.leftArm.rotation.x = qnt.isInMeeting ? (-0.7 + Math.sin(t * 4.5) * 0.28) : (-0.95 + Math.sin(t * 11.0) * 0.16);
      qnt.rightArm.rotation.x = qnt.isInMeeting ? (-0.7 + Math.cos(t * 4.5) * 0.28) : (-0.95 + Math.cos(t * 11.0) * 0.16);
      qnt.head.rotation.x = Math.sin(t * 2.0) * 0.12;
    }
    if (qnt.prop) qnt.prop.position.y = 1.28 + Math.sin(t * 2.4) * 0.04;

    const rsk = agents3D.RISK;
    if (!rsk.isWalking) {
      if (rsk.status === "APPROVED") {
        rsk.head.rotation.x = Math.sin(t * 3.5) * 0.18;
        rsk.head.rotation.y = 0;
      } else {
        rsk.head.rotation.y = Math.sin(t * 3.2) * 0.32;
        rsk.head.rotation.x = 0;
      }
      if (rsk.isInMeeting) {
        rsk.rightArm.rotation.x = -0.75 + Math.sin(t * 4.2) * 0.28;
      }
    }
    if (rsk.prop) rsk.prop.rotation.y = -t * 1.2;

    const exe = agents3D.EXEC;
    const isAuto = exe.status === "AUTO ON";
    if (!exe.isWalking) {
      exe.rightArm.rotation.x = exe.isInMeeting
        ? (-0.75 + Math.sin(t * 4.0) * 0.25)
        : (isAuto ? (-0.65 + Math.abs(Math.sin(t * 5.0)) * -0.5) : (-0.85 + Math.sin(t * 1.5) * 0.08));
      exe.leftArm.rotation.x = -0.9 + Math.sin(t * (isAuto ? 6.0 : 1.5)) * 0.1;
    }

    // Traveling workflow pulses (faster on active coordination link)
    pulses.forEach((p, idx) => {
      const speed = idx === stageIdx ? 0.95 : 0.35;
      const f = (t * speed + p.phase) % 1.0;
      p.orb.position.lerpVectors(p.p1, p.p2, f);
      const s = idx === stageIdx ? 1.45 : 0.85;
      p.orb.scale.set(s, s, s);
    });

    if (camAnim) {
      camera.position.lerp(camAnim.pos, 0.08);
      controls.target.lerp(camAnim.target, 0.08);
      if (camera.position.distanceTo(camAnim.pos) < 0.06) camAnim = null;
    }

    // Update real-time candlestick charts (3 large monitors)
    if (window.chartCanvases) {
      Object.keys(window.chartCanvases).forEach(key => {
        const data = window.chartCanvases[key];
        const latest = window.latestPrices && window.latestPrices[data.sym];
        const lastCandle = data.candles[data.candles.length - 1];

        if (latest && lastCandle) {
          // Use real live bid price as the close for the current M1 candle
          const livePrice = parseFloat(latest.bid);
          if (livePrice > 0) {
            lastCandle.c = livePrice;
            lastCandle.h = Math.max(lastCandle.h, livePrice);
            lastCandle.l = Math.min(lastCandle.l, livePrice);
          }
        }

        const ctx = data.ctx;
        ctx.fillStyle = "#090d16";
        ctx.fillRect(0, 0, 1024, 512);
        ctx.fillStyle = "#38bdf8";
        ctx.font = "bold 32px Inter, sans-serif";
        ctx.fillText(`${data.sym} // M1 REAL-TIME`, 36, 48);

        ctx.strokeStyle = "rgba(56, 189, 248, 0.12)";
        ctx.lineWidth = 1;
        for (let i = 1; i < 5; i++) {
          ctx.beginPath();
          ctx.moveTo(36, i * 96);
          ctx.lineTo(988, i * 96);
          ctx.stroke();
        }

        const candleWidth = 28;
        const spacing = 10;
        data.candles.forEach((cand, i) => {
          const x = 50 + i * (candleWidth + spacing);
          const isGreen = cand.c >= cand.o;
          const col = isGreen ? "#22c55e" : "#ef4444";

          // Calculate scale based on the candles in view
          const minL = Math.min(...data.candles.map(c => c.l));
          const maxH = Math.max(...data.candles.map(c => c.h));
          const range = Math.max(maxH - minL, 0.0001);

          const priceToY = (p) => 440 - ((p - minL) / range) * 340;
          const yOpen = priceToY(cand.o);
          const yClose = priceToY(cand.c);
          const yHigh = priceToY(cand.h);
          const yLow = priceToY(cand.l);

          ctx.strokeStyle = col;
          ctx.lineWidth = 2.5;
          ctx.beginPath();
          ctx.moveTo(x + candleWidth / 2, yHigh);
          ctx.lineTo(x + candleWidth / 2, yLow);
          ctx.stroke();

          ctx.fillStyle = col;
          const bodyY = Math.min(yOpen, yClose);
          const bodyH = Math.max(3, Math.abs(yClose - yOpen));
          ctx.fillRect(x, bodyY, candleWidth, bodyH);
        });

        if (window.chartTextures && window.chartTextures[key]) window.chartTextures[key].needsUpdate = true;
      });
    }

    controls.update();
    renderer.render(scene, camera);

    Object.keys(agents3D).forEach(k => updateBadgePos(k, agents3D[k].anchor));

    // Animate lounge chatters & show bubble ONLY for the currently speaking person
    const chatIdx = Math.floor(t / 6.0) % LOUNGE_CHATS.length;
    const activeSpeaker = Math.floor(t / 2.5) % Math.max(1, loungeChatters.length);
    loungeChatters.forEach((ch, idx) => {
      ch.head.rotation.y = Math.sin(t * 2.2 + idx * 1.7) * 0.25;
      ch.arm.rotation.x = -0.7 + Math.sin(t * 3.5 + idx) * 0.22;
      if (ch.bubEl) {
        if (idx !== activeSpeaker) {
          ch.bubEl.style.display = "none";
          return;
        }
        ch.pg.getWorldPosition(ch.worldPos);
        ch.worldPos.y += (ch.yOffset || 1.05);
        tmpVec.copy(ch.worldPos).project(camera);
        if (tmpVec.z > 1) {
          ch.bubEl.style.display = "none";
        } else {
          ch.bubEl.style.display = "block";
          ch.bubEl.style.left = `${(tmpVec.x * 0.5 + 0.5) * container.clientWidth}px`;
          ch.bubEl.style.top = `${(-tmpVec.y * 0.5 + 0.5) * container.clientHeight}px`;
          const sub = ch.bubEl.querySelector(".fb-sub");
          if (sub) sub.textContent = LOUNGE_CHATS[(chatIdx + ch.lIdx) % LOUNGE_CHATS.length][ch.pIdx];
        }
      }
    });
  }
  animate();

  window.addEventListener("resize", () => {
    camera.aspect = container.clientWidth / container.clientHeight;
    camera.updateProjectionMatrix();
    renderer.setSize(container.clientWidth, container.clientHeight);
  });

  // --- Live State Rendering ---
  function renderState(state) {
    const snap = state.snapshot || {};
    const cio = state.cio || {};
    const agents = state.agents || {};
    const acc = snap.account || {};
    const positions = snap.positions || [];

    mt5Dot.classList.toggle("ok", Boolean(snap.mt5_connected));
    accountMeta.textContent = snap.mt5_connected
      ? `MT5 ${acc.server || "Live"} • Bal: ${acc.balance ?? "--"} ${acc.currency || ""} • Eq: ${acc.equity ?? "--"} • Pos: ${positions.length}`
      : "MT5 Disconnected";

    const autoOn = Boolean(cio.autotrade_enabled);
    btnAutotrade.classList.toggle("on", autoOn);
    btnAutotrade.textContent = autoOn ? "AUTO: ON" : "AUTO: OFF";

    // Update 5 Agent Speech Bubbles & 3D Colors
    Object.keys(agents3D).forEach(k => {
      const ag = agents[k];
      if (!ag) return;
      agents3D[k].status = ag.status;

      const stEl = document.getElementById(`st-${k}`);
      const bubEl = document.getElementById(`bub-${k}`);
      if (stEl) {
        stEl.textContent = ag.status;
        const cleanCls = String(ag.status || "").replace(/\s+/g, "");
        stEl.className = `sig ${cleanCls}`;
      }
      agents3D[k].baseBubble = ag.bubble || "-";
      if (bubEl && !agents3D[k].coordBubble) bubEl.textContent = agents3D[k].baseBubble;

      if (k === "RISK") {
        const col = ag.status === "APPROVED" ? 0x22c55e : 0xef4444;
        agents3D[k].ledMat.color.setHex(col);
        agents3D[k].visorMat.color.setHex(col);
        if (agents3D[k].prop) agents3D[k].prop.material.color.setHex(col);
      } else if (k === "EXEC") {
        const col = autoOn ? 0x22c55e : 0xa78bfa;
        agents3D[k].ledMat.color.setHex(col);
        agents3D[k].visorMat.color.setHex(col);
      }
    });

    // Update Macro Analyst HUD above CIO Decision
    const macro = cio.macro || state.macro || {};
    const mTitleEl = document.getElementById("macroTitle");
    const mPermEl = document.getElementById("macroPerm");
    const mBodyEl = document.getElementById("macroBody");
    if (mTitleEl && mPermEl && mBodyEl) {
      mTitleEl.textContent = `MACRO ANALYST • ${macro.sentiment || "-"} (${macro.regime || "-"}) • F&G ${macro.fng_value ?? 50}`;
      mPermEl.textContent = macro.permission || "CLEAR TO TRADE";
      const evs = macro.upcoming_events || macro.events || [];
      if (evs.length > 0) {
        const ts = String(macro.timestamp_wib || "");
        const ddMm = ts.length >= 10 ? `${ts.slice(8, 10)}/${ts.slice(5, 7)}` : "";
        mBodyEl.textContent = evs.slice(0, 2).map(ev =>
          `• ${ddMm} ${ev.wib || "--:--"} WIB ${ev.title || "News"} | Pv: ${ev.previous || "-"} Fc: ${ev.forecast || "-"} Act: ${ev.actual || "-"}`
        ).join("   ");
      } else {
        mBodyEl.textContent = macro.halt_reason || "Tidak ada berita high-impact terdekat • Aman untuk trading.";
      }
    }

    const recap = cio.recap || {};
    document.getElementById("briefSummary").textContent = cio.verdict || state.briefing?.summary || "-";
    document.getElementById("briefRisk").textContent =
      `Rekap Order (30h): Dibuka ${recap.opened ?? 0} | Hit TP ${recap.hit_tp ?? 0} | Hit SL ${recap.hit_sl ?? 0} • Daily PnL: ${cio.daily_pnl ?? 0} ${acc.currency || ""} • Jurnal: ${cio.journal_count ?? 0}`;
    if (cio.timestamp_utc) {
      document.getElementById("briefTime").textContent = new Date(cio.timestamp_utc).toLocaleTimeString("id-ID");
    }

    const instruments = snap.instruments || {};
    window.latestPrices = instruments;

    // Synchronize 3D charts with real MT5 M1 candles
    if (window.chartCanvases) {
      ["XAUUSD", "BTCUSD", "USOIL"].forEach(sym => {
        const inst = instruments[sym];
        const canvasData = window.chartCanvases[sym];
        if (inst && inst.timeframes && inst.timeframes.M1 && inst.timeframes.M1.candles && canvasData) {
          // Update the candles array from real MT5 M1 data (last 24 candles)
          canvasData.candles = inst.timeframes.M1.candles.slice(-24);
        }
      });
    }

    const decs = cio.decisions || {};
    const cardsHtml = ["XAUUSD", "BTCUSD", "USOIL"].map(sym => {
      const inst = instruments[sym];
      if (!inst) return "";
      const tfs = inst.timeframes || {};
      const plan = inst.plan || {};
      const dec = decs[sym] || {};
      const sig = plan.signal || "WAIT";
      const tfClass = (b) => (String(b || "").startsWith("BULL") ? "BULL" : String(b || "").startsWith("BEAR") ? "BEAR" : "");
      return `
        <article class="inst-card">
          <div class="ic-top">
            <span class="ic-title">${inst.title}</span>
            <span class="ic-badge ${sig}">${sig} • ${plan.score ?? 0}/${plan.max_score ?? 6}</span>
          </div>
          <div class="ic-price-row">
            <span class="ic-price">${inst.bid}</span>
            <span class="ic-spread">Ask ${inst.ask} • Spr ${inst.spread_points}</span>
          </div>
          <div class="tf-row">
            ${["D1", "H4", "H1", "M15", "M5"].map(tf => `<span class="tf-pill ${tfClass(tfs[tf]?.bias)}">${tf}: ${tfs[tf]?.bias || "-"}</span>`).join("")}
          </div>
          <div class="plan-row">
            <div><span>ENTRY</span>${plan.entry ?? "-"}</div>
            <div><span>SL</span>${plan.sl ?? "-"}</div>
            <div><span>CRO (${dec.lot_size ?? 0}L)</span>${dec.risk_status ?? "WAIT"}</div>
            <div><span>TP1</span>${plan.tp1 ?? "-"}</div>
            <div><span>TP2</span>${plan.tp2 ?? "-"}</div>
            <div><span>TP3</span>${plan.tp3 ?? "-"}</div>
          </div>
          <div class="ic-talk">${dec.risk_reason || "-"}</div>
        </article>
      `;
    }).join("");
    cardsGrid.innerHTML = cardsHtml;
  }

  function connectWS() {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${location.host}/ws`);
    ws.onmessage = (ev) => {
      try { renderState(JSON.parse(ev.data)); } catch (e) { console.error(e); }
    };
    ws.onclose = () => setTimeout(connectWS, 2000);
    ws.onerror = () => ws.close();
  }
  connectWS();

  btnAnalyze.addEventListener("click", async () => {
    btnAnalyze.disabled = true;
    btnAnalyze.textContent = "Running...";
    try {
      const resp = await fetch("/api/cio/run", { method: "POST" });
      if (resp.ok) renderState(await resp.json());
    } finally {
      btnAnalyze.disabled = false;
      btnAnalyze.textContent = "Run CIO";
    }
  });

  btnAutotrade.addEventListener("click", async () => {
    const nextState = !btnAutotrade.classList.contains("on");
    const resp = await fetch("/api/autotrade", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ enabled: nextState }),
    });
    if (resp.ok) {
      const data = await resp.json();
      if (data.cio) {
        btnAutotrade.classList.toggle("on", data.autotrade_enabled);
        btnAutotrade.textContent = data.autotrade_enabled ? "AUTO: ON" : "AUTO: OFF";
      }
    }
  });
})();
