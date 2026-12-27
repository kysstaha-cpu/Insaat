import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';

// Hangi model: http://localhost:5173/?model=masa.glb
const modelAdi = new URLSearchParams(location.search).get('model');

const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.shadowMap.enabled = true;
document.body.appendChild(renderer.domElement);

const scene = new THREE.Scene();
scene.background = new THREE.Color('#d9dcdf');
const pmrem = new THREE.PMREMGenerator(renderer);
scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
scene.environmentIntensity = 0.45;

const gunes = new THREE.DirectionalLight('#ffffff', 2);
gunes.position.set(3, 5, 2);
gunes.castShadow = true;
gunes.shadow.mapSize.set(2048, 2048);
scene.add(gunes);

const zemin = new THREE.Mesh(
  new THREE.PlaneGeometry(200, 200),
  new THREE.ShadowMaterial({ opacity: 0.25 }),
);
zemin.rotation.x = -Math.PI / 2;
zemin.receiveShadow = true;
scene.add(zemin);

const camera = new THREE.PerspectiveCamera(40, 1, 0.01, 500);
const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;

function boyutla() {
  renderer.setSize(innerWidth, innerHeight);
  camera.aspect = innerWidth / innerHeight;
  camera.updateProjectionMatrix();
}
addEventListener('resize', boyutla);
boyutla();

function parcalariOku(kok) {
  kok.updateMatrixWorld(true);
  const parcalar = [];
  kok.traverse((o) => {
    if (!o.isMesh) return;
    o.castShadow = true;
    o.receiveShadow = true;
    const b = new THREE.Box3().setFromObject(o).getSize(new THREE.Vector3());
    const m = Array.isArray(o.material) ? o.material : [o.material];
    parcalar.push({
      ad: o.name,
      boyut: b.toArray().map((x) => Math.round(x * 1000) / 1000),
      malzeme: m.map((x) => x.name).join(', '),
      renk: m.map((x) => '#' + x.color.getHexString()).join(', '),
    });
  });
  return parcalar;
}

function goster(kok, mesaj) {
  scene.add(kok);
  const parcalar = parcalariOku(kok);
  const kutu = new THREE.Box3().setFromObject(kok);
  const merkez = kutu.getCenter(new THREE.Vector3());
  const boyut = kutu.getSize(new THREE.Vector3());
  const uzaklik = Math.max(boyut.length(), 0.01) * 1.6;

  zemin.position.y = kutu.min.y;
  gunes.position.copy(merkez).add(new THREE.Vector3(-0.6, 1.2, 0.4).multiplyScalar(uzaklik));
  gunes.target.position.copy(merkez);
  scene.add(gunes.target);
  const g = gunes.shadow.camera;
  g.left = g.bottom = -uzaklik;
  g.right = g.top = uzaklik;
  g.far = uzaklik * 4;
  // Yüzeyde dalgalı gölge çizgileri çıkmasın diye, model boyuna göre pay.
  gunes.shadow.normalBias = ((2 * uzaklik) / gunes.shadow.mapSize.x) * 2;
  g.updateProjectionMatrix();

  camera.position.copy(merkez).add(new THREE.Vector3(0.7, 0.45, 0.9).multiplyScalar(uzaklik));
  controls.target.copy(merkez);
  controls.update();

  document.querySelector('#durum').textContent = mesaj;
  const govde = document.querySelector('#parcalar tbody');
  for (const p of parcalar) {
    const satir = govde.insertRow();
    for (const deger of [p.ad, p.boyut.join(' × '), p.malzeme]) satir.insertCell().textContent = deger;
  }
  document.querySelector('#parcalar').hidden = false;

  // Testler bu nesneyi okuyor.
  window.modelBilgisi = {
    mesaj,
    toplam: boyut.toArray().map((x) => Math.round(x * 1000) / 1000),
    parcalar,
  };
}

const gomulu = window.MODELLER?.[modelAdi];   // uygulama/ içinde model betiğe gömülü gelir
if (gomulu) {
  const ham = Uint8Array.from(atob(gomulu), (c) => c.charCodeAt(0)).buffer;
  new GLTFLoader().parse(ham, '', (gltf) => goster(gltf.scene, modelAdi), (hata) => {
    console.error(hata);
    document.querySelector('#durum').textContent = `"${modelAdi}" açılamadı.`;
  });
} else if (modelAdi) {
  new GLTFLoader().load(
    '/' + encodeURIComponent(modelAdi),
    (gltf) => goster(gltf.scene, modelAdi),
    undefined,
    (hata) => {
      console.error(hata);
      document.querySelector('#durum').textContent =
        `"${modelAdi}" açılamadı. Dosya "aktarim" klasöründe mi, kontrol et.`;
    },
  );
} else {
  const kup = new THREE.Mesh(
    new THREE.BoxGeometry(1, 1, 1),
    new THREE.MeshStandardMaterial({ color: '#d9772b', roughness: 0.5, name: 'Turuncu' }),
  );
  kup.name = 'Deneme_Kupu';
  kup.position.y = 0.5;
  goster(kup, 'three.js çalışıyor (deneme küpü)');
}

// Blender'dan yeni aktarım gelince o modeli kendiliğinden aç.
import.meta.hot?.on('model-degisti', ({ ad }) => {
  if (ad === modelAdi) location.reload();
  else location.search = '?model=' + encodeURIComponent(ad);
});

renderer.setAnimationLoop(() => {
  controls.update();
  renderer.render(scene, camera);
});
