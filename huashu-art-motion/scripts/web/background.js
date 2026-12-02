(() => {
  const tiles = new Map();

  function stops(bg) {
    if (bg.type === 'image') {
      return ['#000', '#fff'].map(color => PAL.mix(color, bg.scrim, bg.opacity));
    }
    return bg.colors || [bg.color];
  }

  function palette(bg, original = {}) {
    const colors = stops(bg);
    const contrast = color => Math.min(...colors.map(stop => PAL.contrast(color, stop)));
    const dark = contrast('#fff') >= contrast('#111');
    const base = window.PALETTES[dark ? 'navy' : 'paper'];
    const choose = (key, min, fallback) =>
      [original[key], base[key]].find(color => color && contrast(color) >= min) || fallback;
    const ink = choose('ink', 4.5, dark ? '#fff' : '#111');
    const surface = original.surface && PAL.contrast(original.surface, ink) >= 4.5
      ? original.surface : base.surface;
    return {
      ...original, bg: colors[0], surface, ink,
      sub: choose('sub', 4.5, ink),
      accent: choose('accent', 3, ink),
      accent2: choose('accent2', 3, ink),
    };
  }

  function makeTile(pattern, ink) {
    const tile = document.createElement('canvas');
    tile.width = tile.height = pattern === 'grain' ? 150 : 36;
    const c = tile.getContext('2d');
    c.fillStyle = ink;
    if (pattern === 'grid') {
      c.globalAlpha = .12;
      c.fillRect(0, 0, 36, 1);
      c.fillRect(0, 0, 1, 36);
    } else if (pattern === 'dots') {
      c.globalAlpha = .17;
      c.beginPath();
      c.arc(18, 18, 1.5, 0, Math.PI * 2);
      c.fill();
    } else {
      const rng = U.rng(318);
      for (let i = 0; i < 2700; i++) {
        c.globalAlpha = .02 + rng() * .09;
        c.fillRect(rng() * 150, rng() * 150, 2, 2);
      }
    }
    return tile;
  }

  function draw(c, bg, image, w, h, progress = 0) {
    c.save();
    if (bg.type === 'image') {
      c.fillStyle = bg.scrim;
      c.fillRect(0, 0, w, h);
      const [fx, fy] = bg.focus || [.5, .5];
      const [from, to] = bg.zoom || [1, 1];
      const p = U.clamp(progress);
      MD.cover(c, image, {w, h, fx, fy, z: U.lerp(from, to, p * p * (3 - 2 * p))});
      c.globalAlpha = bg.opacity;
      c.fillRect(0, 0, w, h);
      c.globalAlpha = 1;
    } else {
      if (bg.type === 'solid') {
        c.fillStyle = bg.color;
      } else {
        const x = w / 2, y = h / 2;
        let gradient;
        if (bg.type === 'radial') {
          gradient = c.createRadialGradient(x, y, 0, x, y, Math.hypot(x, y));
        } else {
          const angle = bg.angle * Math.PI / 180;
          const dx = Math.sin(angle), dy = -Math.cos(angle);
          const radius = Math.abs(dx) * x + Math.abs(dy) * y;
          gradient = c.createLinearGradient(x - dx * radius, y - dy * radius,
            x + dx * radius, y + dy * radius);
        }
        bg.colors.forEach((color, i) => gradient.addColorStop(i / (bg.colors.length - 1), color));
        c.fillStyle = gradient;
      }
      c.fillRect(0, 0, w, h);
    }
    if (bg.pattern) {
      const ink = palette(bg).ink;
      const key = bg.pattern + ink;
      if (!tiles.has(key)) tiles.set(key, makeTile(bg.pattern, ink));
      c.fillStyle = c.createPattern(tiles.get(key), 'repeat');
      c.fillRect(0, 0, w, h);
    }
    c.restore();
  }

  window.MOTION_BACKGROUND = {draw, palette};
})();
