// Demonstration of an exploded lens assembly. Dimensions are illustrative.
export function create(T, width, height, local) {
    const scene = new T.Scene();
    if (!local) scene.background = new T.Color(0x0a1221);
    const aspect = width / height;
    const camera = new T.PerspectiveCamera(28, aspect, 0.1, 80);
    camera.position.z = Math.max(16, 25 / aspect);
    const barrel = new T.Group();
    scene.add(barrel);
    scene.add(new T.HemisphereLight(0xdaf0ff, 0x715848, 1.5));
    for (const [color, intensity, x, y, z] of [
        [0xe9f6ff, 3.2, 3, 6, 3], [0x62c6ff, 4, -2, 1, -4], [0xffbb70, 2, -4, -4, 2]
    ]) {
        const light = new T.DirectionalLight(color, intensity);
        light.position.set(x, y, z);
        scene.add(light);
    }

    const alloy = new T.MeshStandardMaterial({color: 0x506580, roughness: .32, metalness: .48});
    const copper = new T.MeshStandardMaterial({color: 0xf0a45d, roughness: .25, metalness: .4});
    const glass = new T.MeshPhongMaterial({
        color: 0x167ea3, shininess: 75, specular: 0xbafaff, transparent: true, opacity: .7
    });
    const pieces = [];
    function stage(start, end) {
        const group = new T.Group();
        barrel.add(group);
        pieces.push({group, start, end});
        return group;
    }
    function ring(group, radius, bore, depth, material, x = 0) {
        const d = depth / 2, edge = Math.min(.045, d * .5, (radius - bore) * .35);
        const profile = [[bore, -d], [radius - edge, -d], [radius, -d + edge],
            [radius, d - edge], [radius - edge, d], [bore, d], [bore, -d]];
        const geo = new T.LatheGeometry(profile.map(([r, y]) => new T.Vector2(r, y)), 96);
        const mesh = new T.Mesh(geo, material);
        mesh.rotation.z = -Math.PI / 2;
        mesh.position.x = x;
        group.add(mesh);
    }
    const base = stage(-1.15, -4.2);
    ring(base, 1.61, 1.12, .86, alloy);
    for (let i = -3; i <= 3; i++) ring(base, 1.64, 1.60, .046, alloy, i * .09);
    ring(base, 1.62, 1.16, .085, copper, .46);
    for (const sign of [-1, 1]) {
        const cell = stage(sign * .47, sign * 2.2);
        const lens = new T.Mesh(new T.SphereGeometry(1.27, 80, 56), glass);
        lens.scale.x = .2;
        cell.add(lens);
        ring(cell, 1.39, 1.24, .17, alloy);
        ring(cell, 1.40, 1.38, .04, copper);
    }
    ring(stage(0, 0), 1.48, .54, .14, copper);
    const rim = stage(1, 4.1);
    ring(rim, 1.61, 1.18, .54, alloy);
    ring(rim, 1.55, 1.42, .045, copper, .28);
    ring(rim, 1.36, 1.21, .065, copper, .28);

    const ease = t => {
        t = Math.max(0, Math.min(1, t));
        return t * t * (3 - 2 * t);
    };
    return {scene, camera, update(t) {
        const u = ease(t / .9);
        barrel.rotation.set(0, -1.1 + .52 * u, .36, 'YXZ');
        barrel.scale.setScalar(1.38 - .38 * u);
        pieces.forEach(({group, start, end}) => {
            const phase = ease((t - (Math.abs(end) < 3 ? .21 : .05)) / .68);
            group.position.x = start + (end - start) * phase;
        });
    }};
}
