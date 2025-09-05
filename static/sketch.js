let blobs = []
let filterGroup;
let colorOverride = '#ff3f18';
let bgColor = '#000000';
let speedMultiplier = 1.0;
let globalAlpha = 132; 
let globalGravity = 0.12;
let colorPicker, bgColorPicker, speedSlider, alphaSlider, gravitySlider;

function setup() {
  const mainCanvas = createCanvas(windowWidth, windowHeight);
  mainCanvas.elt.style.position = 'absolute';
  mainCanvas.elt.style.left = '0px';
  mainCanvas.elt.style.top = '0px';
  mainCanvas.elt.style.zIndex = '0';
  mainCanvas.elt.style.pointerEvents = 'none';
  clear();

  colorMode(HSL)
  
  svg = SVG().addTo('body').size(width, height)
  // make the SVG overlay cover the full canvas and sit above the main p5 canvas
  try {
    svg.node.style.position = 'absolute';
    svg.node.style.left = '0px';
    svg.node.style.top = '0px';
    svg.node.style.width = '100%';
    svg.node.style.height = '100%';
    svg.node.style.zIndex = '1';
    svg.node.style.pointerEvents = 'none';
  } catch (e) {}
  
  gradientFire = svg.gradient('linear', function(add) {
    add.stop(0, '#ff3f19')
    add.stop(0.8, '#ff9f60')
  }).from(0.5, 1).to(0, 0)
  
  let group = makeFilter()
  filterGroup = group

  // Number of lava blobs scales with screen area (clamped for sensible density)
  let numBlob = Math.max(6, Math.floor(windowWidth / 140));
  
  for(let i = 0; i < numBlob; i++){
    blobs.push(new Lava(group))
  }
  
  filterGroup.fill(colorOverride);
  try { filterGroup.attr({'fill-opacity': globalAlpha / 255}); } catch (e) {}

  // --- Visual controls UI (color, speed, alpha, gravity) ---
  const ctrl = createDiv().class('visual-controls');
  ctrl.style('position','fixed');
  ctrl.style('right','12px');
  ctrl.style('top','12px');
  ctrl.style('z-index','9999');
  ctrl.style('background','rgba(0,0,0,0.45)');
  ctrl.style('padding','8px');
  ctrl.style('border-radius','8px');
  ctrl.style('color','#fff');
  ctrl.style('font-family','monospace');
  ctrl.style('pointer-events','auto');

  // color picker
  colorPicker = createColorPicker(colorOverride);
  colorPicker.parent(ctrl);
  colorPicker.input(() => {
    colorOverride = colorPicker.value();
    try {
      filterGroup.fill(colorOverride);
      filterGroup.attr({'fill-opacity': globalAlpha / 255});
    } catch (e) {}
  });

  // background color picker
  bgColorPicker = createColorPicker(bgColor);
  bgColorPicker.parent(ctrl);
  bgColorPicker.input(() => {
    bgColor = bgColorPicker.value();
  });

  // speed slider
  const speedLabel = createSpan(' speed ').parent(ctrl);
  speedSlider = createSlider(0.4, 2.5, 1.0, 0.05);
  speedSlider.parent(ctrl);
  speedSlider.input(() => { speedMultiplier = speedSlider.value(); });

  // alpha slider
  const alphaLabel = createSpan(' alpha ').parent(ctrl);
  alphaSlider = createSlider(0, 255, globalAlpha, 1);
  alphaSlider.parent(ctrl);
  alphaSlider.input(() => {
    globalAlpha = alphaSlider.value();
    try {
      // update svg group opacity and each blob's fill opacity
      filterGroup.attr({'fill-opacity': globalAlpha / 255});
      for (let b of blobs) {
        try { b.el.attr({'fill-opacity': globalAlpha / 255}); } catch (e) {}
      }
    } catch (e) {}
  });

  // gravity slider
  const gravityLabel = createSpan(' gravity ').parent(ctrl);
  gravitySlider = createSlider(0.01, 0.6, globalGravity, 0.01);
  gravitySlider.parent(ctrl);
  gravitySlider.input(() => { globalGravity = gravitySlider.value(); });

  // small spacer
  const spacer = createDiv().parent(ctrl);
  spacer.style('height','4px');
}

// Hide/show visual controls on mouse idle
let hideTimeout;
document.addEventListener('mousemove', () => {
  const controls = document.querySelector('.visual-controls');
  if (!controls) return;
  controls.classList.remove('hidden');
  clearTimeout(hideTimeout);
  hideTimeout = setTimeout(() => {
    controls.classList.add('hidden');
  }, 2000);
});

function makeFilter() {
  let filter = svg.element('filter').attr('id', 'goo')
  
  filter.add(svg.element('feGaussianBlur').attr({
    in: "SourceGraphic", 
    stdDeviation: 4,
    result: "blur",
  }))
  
  filter.add(svg.element('feColorMatrix').attr({
    in: "blur",
    type: "matrix",
    values: "1 0 0 0 0  0 1 0 0 0  0 0 1 0 0  0 0 0 19 -9",
    result: "goo",
  }))
  
  filter.add(svg.element('feComposite').attr({
    in: "SourceGraphic",
    in2: "goo",
    operator: "atop",
  }))
  
  return svg.group().attr('filter', 'url(#goo)')
}

function draw() {
  background(bgColor);
  for (let blob of blobs) blob.update()
}

class Lava {
  constructor(group) {
    this.pos = createVector(random(width), random(0, height))
    this.vel = createVector(0, 0)
    this.temp = 1
    
    this.size = random(Math.max(40, width * 0.06), Math.max(80, width * 0.18))
    this.sizeTime = random(1000)
    
    this.el = svg
      .ellipse(this.size, this.size)
      .center(this.pos.x, this.pos.y)
    group.add(this.el)
    try { this.el.attr({'fill-opacity': globalAlpha / 255}); } catch (e) {}
  }
  
  update() {
    let a = this.sizeTime, as = 0.2
    let sizeX = (1 + sin(a) * as) * this.size
    let sizeY = (1 + sin(a + PI) * as) * this.size
    
    // gravity/acceleration is now controlled by globalGravity and affected by speedMultiplier
    let acc = createVector(0, map(this.pos.y, 0, height, 1, -1) * globalGravity / this.size);
    acc.mult(speedMultiplier * 1.2);
    this.vel.add(acc);
    this.vel.limit(0.6 * speedMultiplier);
    this.pos.add(this.vel);

    this.sizeTime += (abs(this.vel.mag()) * 0.05 + 0.005) * speedMultiplier * 1.5;

    // keep SVG fill in sync with color control and opacity
    try {
      this.el.fill(colorOverride);
      this.el.attr({'fill-opacity': globalAlpha / 255});
    } catch (e) {}

    // clamp to window bounds so blobs stay on screen
    this.pos.x = constrain(this.pos.x, 0, width);
    this.pos.y = constrain(this.pos.y, 0, height);

    this.el
      .size(sizeX, sizeY)
      .center(this.pos.x, this.pos.y)
  }
}

// === CHAOS MODE ADD-ON (keeps existing lava code intact) ===
let chaosP5 = null;

// Start an overlayed p5 instance that renders chaotic particles.
function startChaos() {
  if (chaosP5) return; // already running

  chaosP5 = new p5((sk) => {
    const NUM_PARTICLES = 120;
    const particles = [];

    sk.setup = function () {
      const c = sk.createCanvas(windowWidth, windowHeight);
      c.elt.style.position = 'absolute';
      c.elt.style.left = '0px';
      c.elt.style.top = '0px';
      c.elt.style.zIndex = '2'; // above svg
      c.elt.style.pointerEvents = 'none';
      sk.colorMode(sk.HSL);
      sk.noStroke();

      // hide the svg overlay while chaos runs so we don't see duplicate visuals
      try { if (typeof svg !== 'undefined' && svg.node) svg.node.style.display = 'none'; } catch (e) {}

      for (let i = 0; i < NUM_PARTICLES; i++) {
        // give each particle a single random initial angle + speed and let it coast
        const angle = sk.random(0, sk.TWO_PI);
        const minSpeed = 0.6;
        const maxSpeed = 2.0;
        const speed = sk.random(minSpeed, maxSpeed);
        particles.push({
          x: sk.random(sk.width),
          y: sk.random(sk.height),
          vx: Math.cos(angle) * speed,
          vy: Math.sin(angle) * speed,
          r: sk.random(Math.max(4, sk.width * 0.005), Math.max(10, sk.width * 0.03)),
          hue: sk.random(0, 360),
        });
      }

      sk.windowResized = function () {
        sk.resizeCanvas(windowWidth, windowHeight);
        for (let p of particles) {
          p.x = Math.min(p.x, sk.width);
          p.y = Math.min(p.y, sk.height);
        }
      };
    };

    sk.draw = function () {
      sk.fill(0, 0, 0, 0.12 * 255);
      sk.rect(0, 0, sk.width, sk.height);

      for (let p of particles) {
        // simple constant-velocity motion (initial vx,vy only), scaled by speedMultiplier
        p.x += p.vx * speedMultiplier;
        p.y += p.vy * speedMultiplier;

        // bounce off canvas edges like the classic DVD logo
        if (p.x < 0) { p.x = 0; p.vx *= -1; }
        if (p.x > sk.width) { p.x = sk.width; p.vx *= -1; }
        if (p.y < 0) { p.y = 0; p.vy *= -1; }
        if (p.y > sk.height) { p.y = sk.height; p.vy *= -1; }

        // draw particle with global alpha scaling
        const alpha = (globalAlpha / 255.0) * 0.8;
        sk.fill(p.hue, 70, 60, alpha);
        sk.circle(p.x, p.y, p.r * 2);
      }
    };
  });
}

// Stop and remove the chaos overlay
function stopChaos() {
  if (chaosP5) {
    try { if (typeof svg !== 'undefined' && svg.node) svg.node.style.display = 'block'; } catch (e) {}
    chaosP5.remove();
    chaosP5 = null;
  }
}

function windowResized() {
  resizeCanvas(windowWidth, windowHeight);
  try { if (typeof svg !== 'undefined' && svg.size) svg.size(windowWidth, windowHeight); } catch (e) {}
}

// Key controls: 'C' to start chaos overlay, 'L' to return to lava-only
function keyPressed() {
  if (key === 'c' || key === 'C') {
    startChaos();
  } else if (key === 'l' || key === 'L') {
    stopChaos();
  }
}
