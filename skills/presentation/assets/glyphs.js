// Animated symbols for dm.scene. Each draws in a 60x60 box centred on 0,0 and returns an updater
// called with { rate, level, on, phase, time }. Colour comes from --a, set by the engine.
(() => {
  const TAU = Math.PI * 2;
  let clips = 0;
  const repeat = (n, f) => Array.from({ length: n }, (_, i) => f(i)).join("");
  const at = (g, sel) => g.querySelector(sel);
  const all = (g, sel) => [...g.querySelectorAll(sel)];
  const spin = (node, deg) => node.setAttribute("transform", `rotate(${deg.toFixed(1)})`);
  const fade = (node, v) => { node.style.opacity = Math.max(0, Math.min(1, v)).toFixed(3); };
  const still = (markup) => (g) => { g.innerHTML = markup; return () => {}; };
  const wave = (x0, x1, y, amp, len, shift) => {
    let d = "";
    for (let x = x0; x <= x1; x += 2) d += `${d ? "L" : "M"}${x},${(y + amp * Math.sin((x / len) * TAU - shift)).toFixed(2)}`;
    return d;
  };
  const coil = (x, n, flip = 1) => `M${x},-20` + repeat(n, () => `a${6 * flip},5 0 0 ${flip > 0 ? 1 : 0} 0,${40 / n}`);

  const kinds = {
    box: ["cyan", still('<path class="gd" d="M0,-25L22,-13V13L0,25L-22,13V-13Z"/><path class="gl" d="M-22,-13L0,0L22,-13M0,0V25"/><path class="gs" d="M0,-25L22,-13L0,0L-22,-13Z"/>')],
    process: ["cyan", (g) => {
      g.innerHTML = `<g class="rot">${repeat(8, (i) => `<rect class="gf" x="-5" y="-27" width="10" height="12" rx="2.5" transform="rotate(${i * 45})"/>`)}<circle class="gd" r="19"/></g><circle class="gl" r="8"/>`;
      const rot = at(g, ".rot");
      return ({ phase }) => spin(rot, phase * 120);
    }],
    chip: ["amber", (g) => {
      const pins = repeat(5, (i) => { const p = -14 + i * 7; return `M${p},-28V-20M${p},20V28M-28,${p}H-20M20,${p}H28`; });
      g.innerHTML = `<path class="gm" d="${pins}"/><rect class="gd" x="-21" y="-21" width="42" height="42" rx="6"/><rect class="gf core" x="-12" y="-12" width="24" height="24" rx="4"/><path class="gl thin" d="M-12,-4H-17M-12,4H-17M12,-4H17M12,4H17M-4,-12V-17M4,-12V-17M-4,12V17M4,12V17"/>`;
      const core = at(g, ".core");
      return ({ rate, time }) => fade(core, 0.42 + 0.4 * rate + 0.1 * rate * Math.sin(time * 5));
    }],
    pump: ["green", (g) => {
      g.innerHTML = `<path class="gd" d="M0,-24H28V-11H21A24,24 0 1 1 0,-24Z"/><circle class="gl thin" r="18"/><g class="rot">${repeat(6, (i) => `<path class="gl vane" d="M4,0C9,-1 14,-5 15,-11" transform="rotate(${i * 60})"/>`)}</g><circle class="gf" r="4.5"/>`;
      const rot = at(g, ".rot");
      return ({ phase }) => spin(rot, phase * 420);
    }],
    fan: ["blue", (g) => {
      g.innerHTML = `<rect class="gd" x="-28" y="-28" width="56" height="56" rx="10"/><circle class="gl thin" r="24.5"/><g class="rot">${repeat(5, (i) => `<path class="gs" d="M-2,-4C-11,-10 -9,-22 3,-22.5C13,-22 13,-13 3,-3Z" transform="rotate(${i * 72})"/>`)}</g><circle class="gf" r="5"/>`;
      const rot = at(g, ".rot");
      return ({ phase }) => spin(rot, phase * 540);
    }],
    radiator: ["cyan", (g) => {
      g.innerHTML = `<rect class="gd" x="-28" y="-24" width="56" height="48" rx="6"/><path class="gm thin" d="${repeat(11, (i) => `M${-17.5 + i * 3.5},-19V19`)}"/><path class="gl tube" d="M-20,-15H20M-20,-5H20M-20,5H20M-20,15H20"/><rect class="gf" x="-25" y="-20" width="6" height="40" rx="3"/><rect class="gf" x="19" y="-20" width="6" height="40" rx="3"/><path class="spark" d="M-20,-15H20M-20,-5H20M-20,5H20M-20,15H20"/>`;
      const spark = at(g, ".spark");
      return ({ phase }) => spark.setAttribute("stroke-dashoffset", (-phase * 60).toFixed(1));
    }],
    tank: ["cyan", (g) => {
      const id = `gclip${++clips}`;
      g.innerHTML = `<clipPath id="${id}"><rect x="-20" y="-25" width="40" height="50" rx="8"/></clipPath><rect class="gd" x="-22" y="-27" width="44" height="54" rx="10"/><g clip-path="url(#${id})"><path class="gs back"/><path class="gf front" style="opacity:.6"/></g><path class="gm thin" d="M12,-12H18M12,0H18M12,12H18"/>`;
      const back = at(g, ".back"), front = at(g, ".front");
      return ({ level, time, rate }) => {
        const y = 25 - 48 * level, amp = 1 + 1.2 * rate;
        back.setAttribute("d", `${wave(-20, 20, y, amp, 26, time * 1.7 + 2)}V26H-20Z`);
        front.setAttribute("d", `${wave(-20, 20, y + 1, amp, 34, -time * 2.2)}V26H-20Z`);
      };
    }],
    battery: ["green", (g) => {
      g.innerHTML = `<rect class="gf" x="-7" y="-28" width="14" height="6" rx="2"/><rect class="gd" x="-18" y="-23" width="36" height="50" rx="7"/>${repeat(5, (i) => `<rect class="gf seg" x="-13" y="${14.5 - i * 8.6}" width="26" height="6.4" rx="2"/>`)}`;
      const segs = all(g, ".seg");
      return ({ level }) => segs.forEach((s, i) => fade(s, 0.1 + 0.85 * Math.max(0, Math.min(1, level * 5 - i))));
    }],
    valve: ["green", (g) => {
      g.innerHTML = '<path class="gd" d="M-27,-12V16L27,-12V16Z"/><path class="gf fill" d="M-27,-12V16L27,-12V16Z"/><path class="gl" d="M0,2V-16"/><g transform="translate(0,-17)"><rect class="gf handle" x="-15" y="-3" width="30" height="6" rx="3"/></g>';
      const handle = at(g, ".handle"), fill = at(g, ".fill");
      return ({ level }) => { spin(handle, 90 - 90 * level); fade(fill, 0.55 * level); };
    }],
    motor: ["blue", (g) => {
      g.innerHTML = `<circle class="gd" r="25"/>${repeat(6, (i) => `<rect class="gs" x="-4" y="-22" width="8" height="8" rx="1.5" transform="rotate(${i * 60})"/>`)}<g class="rot"><circle class="gl" r="11"/><path class="gf" d="M0,-11A11,11 0 0 1 0,11Z"/></g><circle class="gdot" r="3"/>`;
      const rot = at(g, ".rot");
      return ({ phase }) => spin(rot, phase * 420);
    }],
    sensor: ["purple", (g) => {
      g.innerHTML = '<circle class="gd" r="9"/><circle class="gf" r="4.5"/><path class="gl ring" d="M-12,-12A17,17 0 0 1 12,-12M12,12A17,17 0 0 1 -12,12"/><path class="gl ring" d="M-18,-18A25.5,25.5 0 0 1 18,-18M18,18A25.5,25.5 0 0 1 -18,18"/>';
      const rings = all(g, ".ring");
      return ({ time, on }) => rings.forEach((r, i) => fade(r, on ? 0.3 + 0.65 * (0.5 + 0.5 * Math.sin(time * 4 - i * 1.5)) : 0.15));
    }],
    controller: ["purple", (g) => {
      g.innerHTML = '<rect class="gd" x="-28" y="-22" width="56" height="44" rx="7"/><rect class="gm thin" x="-22" y="-16" width="44" height="22" rx="3"/><path class="gl trace"/><circle class="gf led" cx="-18" cy="14" r="2.6"/><path class="gm" d="M-10,14H4M10,14H20"/>';
      const trace = at(g, ".trace"), led = at(g, ".led");
      return ({ time, rate, on }) => {
        trace.setAttribute("d", wave(-19, 19, -5, on ? 2.5 + 4 * rate : 0.3, 16, time * 4));
        fade(led, on ? 0.45 + 0.5 * Math.sin(time * 6) : 0.1);
      };
    }],
    server: ["blue", (g) => {
      g.innerHTML = repeat(3, (i) => `<rect class="gd" x="-26" y="${-26 + i * 18}" width="52" height="15" rx="4"/><circle class="gf led" cx="-19" cy="${-18.5 + i * 18}" r="2.5"/><rect class="gm thin" x="-10" y="${-20.5 + i * 18}" width="30" height="4" rx="2"/><rect class="gf bar" x="-10" y="${-20.5 + i * 18}" width="30" height="4" rx="2"/>`);
      const leds = all(g, ".led"), bars = all(g, ".bar");
      return ({ time, rate, on }) => {
        leds.forEach((n, i) => fade(n, on ? 0.35 + 0.65 * (Math.sin(time * (5 + 9 * rate) + i * 2.1) > -0.2 ? 1 : 0) : 0.1));
        bars.forEach((n, i) => n.setAttribute("width", (30 * Math.max(0.04, Math.min(1, rate * (0.85 + 0.15 * Math.sin(time * 3 + i * 2))))).toFixed(1)));
      };
    }],
    database: ["amber", (g) => {
      g.innerHTML = '<path class="gd" d="M-23,-18V18A23,8 0 0 0 23,18V-18"/><path class="gl thin" d="M-23,-6A23,8 0 0 0 23,-6M-23,6A23,8 0 0 0 23,6"/><ellipse class="gs" cy="-18" rx="23" ry="8"/><ellipse class="gl" cy="-18" rx="23" ry="8"/><path class="gl scan" d="M-23,0A23,8 0 0 0 23,0"/>';
      const scan = at(g, ".scan");
      return ({ phase, rate }) => { scan.setAttribute("transform", `translate(0,${(-18 + ((phase * 40) % 36)).toFixed(1)})`); fade(scan, rate * 3); };
    }],
    queue: ["amber", (g) => {
      g.innerHTML = `<path class="gd" d="M-29,-14H29V14H-29"/>${repeat(5, (i) => `<rect class="gf slot" x="${18 - i * 11}" y="-9" width="8" height="18" rx="2"/>`)}`;
      const slots = all(g, ".slot");
      return ({ level }) => slots.forEach((s, i) => fade(s, 0.08 + 0.87 * Math.max(0, Math.min(1, level * 5 - i))));
    }],
    user: ["blue", still('<circle class="gd" cy="-11" r="11"/><path class="gd" d="M-22,25C-22,8 -12,4 0,4S22,8 22,25Z"/><circle class="gs" cy="-11" r="6"/>')],
    cloud: ["blue", still('<path class="gd" d="M-17,18A12,12 0 0 1 -18,-5A16,16 0 0 1 12,-11A14.5,14.5 0 0 1 17,18Z"/><path class="gl thin" d="M-10,7H10M-5,12H5"/>')],
    document: ["blue", still('<path class="gd" d="M-18,-26H8L18,-16V26H-18Z"/><path class="gl thin" d="M8,-26V-16H18M-11,-6H11M-11,3H11M-11,12H4"/>')],
    source: ["amber", (g) => {
      g.innerHTML = '<circle class="gd" r="25"/><path class="gl trace"/>';
      const trace = at(g, ".trace");
      return ({ time, on, rate }) => trace.setAttribute("d", wave(-16, 16, 0, on ? 5 + 5 * rate : 0.3, 32, time * 4));
    }],
    dcsource: ["amber", still('<circle class="gd" r="25"/><path class="gl" d="M-7,-10H7M0,-17V-3M-7,11H7"/>')],
    switch: ["green", (g) => {
      g.innerHTML = '<path class="gl" d="M-28,6H-16M16,6H28"/><g transform="translate(-14,6)"><path class="gl lever" d="M0,0H28"/></g><circle class="gd" cx="-14" cy="6" r="4"/><circle class="gd" cx="14" cy="6" r="4"/>';
      const lever = at(g, ".lever");
      return ({ level }) => spin(lever, -34 * (1 - level));
    }],
    mosfet: ["green", (g) => {
      g.innerHTML = '<circle class="gd" r="26"/><path class="gl" d="M-26,0H-10M-10,-12V12M10,-26V-10H-3M10,26V10H-3"/><path class="gm" d="M-4,-15V15"/><path class="gl channel" d="M-4,-15V15" style="stroke-width:5"/>';
      const channel = at(g, ".channel");
      return ({ level }) => fade(channel, level);
    }],
    diode: ["orange", (g) => {
      g.innerHTML = '<path class="gl" d="M-28,0H-11M11,0H28M11,-14V14"/><path class="gd" d="M-11,-14L11,0L-11,14Z"/><path class="gf lit" d="M-11,-14L11,0L-11,14Z"/>';
      const lit = at(g, ".lit");
      return ({ level }) => fade(lit, 0.1 + 0.8 * level);
    }],
    resistor: ["orange", (g) => {
      const d = "M-29,0H-20L-16,-11L-9,11L-2,-11L5,11L12,-11L17,0H29";
      g.innerHTML = `<path class="gf glow" d="${d}" style="fill:none;stroke:var(--a);stroke-width:12;stroke-linejoin:round"/><path class="gl" d="${d}"/>`;
      const glow = at(g, ".glow");
      return ({ rate }) => fade(glow, 0.05 + 0.4 * rate);
    }],
    capacitor: ["cyan", (g) => {
      g.innerHTML = `<path class="gl" d="M0,-28V-7M0,7V28"/><rect class="gf" x="-21" y="-9" width="42" height="4" rx="2"/><rect class="gf" x="-21" y="5" width="42" height="4" rx="2"/>${repeat(5, (i) => `<path class="gl thin q" d="M${-18 + i * 9},-15h5m-2.5,-2.5v5M${-18 + i * 9},15h5"/>`)}`;
      const charges = all(g, ".q");
      return ({ level }) => charges.forEach((q, i) => fade(q, level * 5 - i));
    }],
    inductor: ["purple", (g) => {
      g.innerHTML = `<ellipse class="gl thin field" rx="28" ry="12"/><ellipse class="gl thin field" rx="28" ry="21"/><path class="gl" d="M-29,0H-20${repeat(4, () => "a5,8 0 0 1 10,0")}H29"/>`;
      const field = all(g, ".field");
      return ({ level }) => field.forEach((f, i) => fade(f, level * (0.9 - 0.35 * i)));
    }],
    transformer: ["purple", (g) => {
      g.innerHTML = `<path class="gm" d="M-3,-24V24M3,-24V24"/><path class="gl" d="${coil(-11, 4)}"/><path class="gl" d="${coil(11, 4, -1)}"/><rect class="gf flux" x="-6" y="-25" width="12" height="50" rx="4"/>`;
      const flux = at(g, ".flux");
      return ({ rate, time }) => fade(flux, rate * (0.3 + 0.2 * Math.sin(time * 6)));
    }],
    gauge: ["cyan", (g) => {
      const arc = "M-17,17A24,24 0 1 1 17,17";
      g.innerHTML = `<path class="gm" d="${arc}" style="stroke-width:5"/><path class="gl dial" d="${arc}" style="stroke-width:5"/><g class="rot"><path class="gl" d="M0,4V-17"/></g><circle class="gdot" r="4"/>`;
      const rot = at(g, ".rot"), dial = at(g, ".dial"), length = 24 * TAU * 0.75;
      return ({ level }) => { spin(rot, -135 + 270 * level); dial.setAttribute("stroke-dasharray", `${(length * level).toFixed(1)} 999`); };
    }],
    lamp: ["amber", (g) => {
      g.innerHTML = `<g class="rays">${repeat(8, (i) => `<path class="gl" d="M0,-24V-29" transform="translate(0,-4) rotate(${i * 45})"/>`)}</g><circle class="gd" cy="-4" r="17"/><circle class="gf bulb" cy="-4" r="17"/><path class="gm" d="M-6,17H6M-4,22H4"/>`;
      const rays = at(g, ".rays"), bulb = at(g, ".bulb");
      return ({ level }) => { fade(rays, level); fade(bulb, 0.08 + 0.75 * level); };
    }],
    heater: ["red", (g) => {
      g.innerHTML = '<path class="gd" d="M0,-28C5,-14 20,-9 20,8A20,20 0 0 1 -20,8C-20,-2 -12,-5 -9,-15C-5,-11 -2,-16 0,-28Z"/><path class="gf in" d="M1,-9C3,-1 10,2 10,11A10,10 0 0 1 -10,11C-10,5 -3,3 1,-9Z"/>';
      const inner = at(g, ".in");
      return ({ rate, time }) => { inner.setAttribute("transform", `scale(${(0.75 + 0.25 * rate + 0.05 * Math.sin(time * 9)).toFixed(3)})`); fade(inner, 0.25 + 0.7 * rate); };
    }],
  };
  window.sceneGlyphs = kinds;
})();
