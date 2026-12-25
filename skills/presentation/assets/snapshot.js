// Freeze rendered values, not animation instructions. Shared by the page and its opaque widgets.
(() => {
  function copyStyle(style, into) {
    for (const property of style) {
      const value = style.getPropertyValue(property).replace(/url\(["']?[^"')]*#([^"')]+)["']?\)/g, 'url("#$1")');
      into.style.setProperty(property, value);
    }
    into.style.animation = "none";
    into.style.transition = "none";
  }

  function freeze(root) {
    let clone = root.cloneNode(true);
    const originals = [root, ...root.querySelectorAll("*")];
    const copies = [clone, ...clone.querySelectorAll("*")];
    const pseudos = [];
    originals.forEach((node, index) => {
      const copy = copies[index];
      const style = getComputedStyle(node);
      for (const attr of [...copy.attributes]) {
        if (/^on/i.test(attr.name)) copy.removeAttribute(attr.name);
      }
      copyStyle(style, copy);
      for (const pseudo of ["::before", "::after"]) {
        const computed = getComputedStyle(node, pseudo);
        if (computed.content === "none" || computed.content === "normal" || !computed.content) continue;
        const rules = document.createElement("span");
        copyStyle(computed, rules);
        copy.setAttribute("data-snapshot-node", String(index));
        pseudos.push(`[data-snapshot-node="${index}"]${pseudo}{${rules.style.cssText}}`);
      }
      if (node instanceof SVGElement) {
        for (const attr of node.attributes) {
          const property = node[attr.name];
          const value = property?.animVal;
          if (value === undefined) continue;
          if (property instanceof SVGAnimatedEnumeration) continue;
          if (typeof value === "number" || typeof value === "string") copy.setAttribute(attr.name, value);
          else if (typeof value.valueAsString === "string") copy.setAttribute(attr.name, value.valueAsString);
          else if (["x", "y", "width", "height"].every((key) => typeof value[key] === "number")) {
            copy.setAttribute(attr.name, `${value.x} ${value.y} ${value.width} ${value.height}`);
          } else if (typeof value.numberOfItems === "number") {
            const items = Array.from({ length: value.numberOfItems }, (_, i) => {
              const item = value.getItem(i);
              if (item.matrix) {
                const m = item.matrix;
                return `matrix(${m.a} ${m.b} ${m.c} ${m.d} ${m.e} ${m.f})`;
              }
              return item.valueAsString ?? item.value;
            });
            if (items.every((item) => item !== undefined)) copy.setAttribute(attr.name, items.join(" "));
          }
        }
        if (node.animatedPoints) copy.setAttribute("points", Array.from(
          { length: node.animatedPoints.numberOfItems }, (_, i) => {
            const point = node.animatedPoints.getItem(i);
            return `${point.x},${point.y}`;
          }).join(" "));
        const tag = node.tagName.toLowerCase();
        if (["rect", "circle", "ellipse"].includes(tag)) {
          // Safari's zoomed computed CSS lengths are not portable SVG user coordinates.
          const box = node.getBBox();
          const geometry = tag === "rect" ? { x: box.x, y: box.y, width: box.width, height: box.height }
            : { cx: box.x + box.width / 2, cy: box.y + box.height / 2,
              ...(tag === "circle" ? { r: box.width / 2 } : { rx: box.width / 2, ry: box.height / 2 }) };
          for (const [name, value] of Object.entries(geometry)) {
            copy.setAttribute(name, value);
            copy.style.setProperty(name, `${value}px`);
          }
        }
        if (node.transform && node.getCTM && node.tagName.toLowerCase() !== "svg") {
          const own = node.getCTM();
          const parent = node.parentElement?.getCTM?.();
          if (own && parent) {
            const m = parent.inverse().multiply(own);
            copy.style.transform = `matrix(${m.a}, ${m.b}, ${m.c}, ${m.d}, ${m.e}, ${m.f})`;
            copy.style.transformOrigin = "0 0";
            copy.style.transformBox = "view-box";
          }
        }
      }
      if (node instanceof HTMLInputElement) {
        copy.setAttribute("value", node.value);
        copy.toggleAttribute("checked", node.checked);
      }
      if (node instanceof HTMLTextAreaElement) copy.textContent = node.value;
      if (node instanceof HTMLOptionElement) copy.toggleAttribute("selected", node.selected);
      if (node instanceof HTMLCanvasElement) {
        const image = document.createElement("img");
        image.src = node.toDataURL();
        image.style.cssText = copy.style.cssText;
        image.width = node.width;
        image.height = node.height;
        copy.replaceWith(image);
      }
    });
    const rect = root.getBoundingClientRect();
    if (root instanceof SVGSVGElement) {
      clone.style.width = `${rect.width}px`;
      clone.style.height = `${rect.height}px`;
      clone.style.zoom = "1";
      clone.style.margin = "0"; // Centring belongs to the page; inside the image it would crop the drawing.
    }
    clone.querySelectorAll("script, style, link, iframe, object, embed, animate, animateMotion, animateTransform, set")
      .forEach((node) => node.remove());
    if (root instanceof HTMLBodyElement) {
      const wrapper = document.createElement("div");
      for (const attr of clone.attributes) wrapper.setAttribute(attr.name, attr.value);
      wrapper.append(...clone.childNodes);
      clone = wrapper;
    }
    if (pseudos.length) {
      const styles = document.createElement("style");
      styles.textContent = pseudos.join("\n");
      clone.append(styles);
    }
    return { html: new XMLSerializer().serializeToString(clone), width: Math.ceil(rect.width), height: Math.ceil(rect.height) };
  }
  async function rasterize(root) {
    const snapshot = freeze(root);
    const copy = document.createElement("img");
    const style = getComputedStyle(root);
    // Paint effects are already in the pixels; only layout belongs on the replacement.
    for (const property of ["display", "margin-top", "margin-right", "margin-bottom", "margin-left",
      "vertical-align", "position", "top", "right", "bottom", "left", "float", "clear",
      "align-self", "justify-self", "order", "grid-area", "flex"]) {
      copy.style.setProperty(property, style.getPropertyValue(property));
    }
    const rect = root.getBoundingClientRect();
    copy.style.width = `${rect.width}px`;
    copy.style.height = `${rect.height}px`;
    copy.style.maxWidth = "100%";
    copy.style.zoom = "1";
    const image = new Image();
    image.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(snapshot.html)}`;
    await image.decode();
    const canvas = document.createElement("canvas");
    const scale = window.devicePixelRatio || 1;
    canvas.width = Math.ceil(snapshot.width * scale);
    canvas.height = Math.ceil(snapshot.height * scale);
    canvas.getContext("2d").drawImage(image, 0, 0, canvas.width, canvas.height);
    copy.src = canvas.toDataURL();
    if (copy.getAttribute("src") === "data:,") throw new Error("SVG snapshot exceeds browser image limits");
    return { ...snapshot, html: copy.outerHTML };
  }

  async function snapshot(root) {
    if (root instanceof SVGSVGElement) return rasterize(root);
    const result = freeze(root);
    const drawing = new DOMParser().parseFromString(result.html, "text/html").body.firstElementChild;
    const originals = [...root.querySelectorAll("svg")].filter((svg) => !svg.parentElement.closest("svg"));
    const copies = [...drawing.querySelectorAll("svg")].filter((svg) => !svg.parentElement.closest("svg"));
    const images = await Promise.all(originals.map(rasterize));
    images.forEach((image, i) => { copies[i].outerHTML = image.html; });
    result.html = drawing.outerHTML;
    return result;
  }

  window.presentationFreeze = freeze;
  window.presentationSnapshot = snapshot;
})();
