// StockSense enclosure and weighing platform. Print in PETG, 0.2 mm layers, 4 walls.
// part: "controller_base", "controller_lid", "platform_base", "platform_top", "assembly"
part = "assembly";
$fn = 48;

// Controller box for the 100 x 100 mm rev B board
pcb = [100, 100, 1.6];
hole = 4;               // mounting hole inset
wall = 2.4;
gap = 2;                // around the board
inner = [pcb.x + 2*gap, pcb.y + 2*gap, 34];
outer = [inner.x + 2*wall, inner.y + 2*wall, inner.z + wall];
standoff = 7;
cell_d = 21;            // 2 x 18650 lie beside the board
batt = [inner.x, 46, 34];

// Platform for an 80 x 12.7 x 12.7 mm single-point load cell
plate = [200, 150];
bar = [80, 12.7, 12.7];
bar_holes = [[-35, 0], [-20, 0], [20, 0], [35, 0]]; // M4 at the fixed end, M5 at the free end
travel = 1.2;           // gap of the overload stops: the cell deflects 0.5 mm at full load

module rbox(s, r) { linear_extrude(s.z) offset(r) offset(-r) square([s.x, s.y]); }

module controller_base() {
  full = [outer.x, outer.y + batt.y, outer.z];
  difference() {
    rbox(full, 6);
    translate([wall, wall, wall]) rbox([inner.x, inner.y, 99], 4);
    translate([wall, outer.y, wall]) rbox([inner.x, batt.y - wall, 99], 4);
    // gasket groove for 2 mm silicone cord
    translate([0, 0, full.z - 1.4]) linear_extrude(2) difference() {
      translate([0.7, 0.7]) offset(5.3) offset(-5.3) square([full.x - 1.4, full.y - 1.4]);
      translate([1.7, 1.7]) offset(4.3) offset(-4.3) square([full.x - 3.4, full.y - 3.4]);
    }
    z = wall + standoff + pcb.z;
    translate([wall + gap + 17 - 6.7, -1, z + 1.6 - 4]) cube([13.4, wall + 2, 8]);          // USB-C, wide enough for the plug body
    translate([wall + gap + 28 - 2.5, -1, z + 0.5]) cube([10.5, wall + 2, 9]);              // screw terminal
    for (y = [13, 33, 53]) translate([-1, outer.y - wall - gap - y - 3, z + 8]) rotate([0, 90, 0]) cylinder(d = 8, h = wall + 2); // load-cell cables, M8 gland
    translate([outer.x/2 - 12, outer.y - wall - 1, wall + 18]) cube([14, wall + 2, 20]);    // battery lead
    for (x = tabs()) translate([x - 0.4, wall - 1.6, full.z - 5.2]) cube([12.8, 3, 2.2]);    // slots for the lid tabs
    // downward-facing louvres, away from splashes
    for (i = [0:5]) translate([outer.x - wall - 1, 26 + i*8, wall + 6]) rotate([0, -35, 0]) cube([wall + 6, 4, 1.6]);
  }
  for (x = [hole, pcb.x - hole], y = [hole, pcb.y - hole]) translate([wall + gap + x, wall + gap + y, wall - 0.01])
    difference() { cylinder(d = 7, h = standoff); translate([0, 0, 1]) cylinder(d = 4, h = standoff); } // M3 heat-set insert
  // cradles for the cells
  for (x = [22, 62, 88]) translate([x, outer.y, wall - 0.01]) difference() {
    cube([3, batt.y - wall, 12]);
    for (k = [0, 1]) translate([-1, 11 + k*(cell_d), 11]) rotate([0, 90, 0]) cylinder(d = cell_d - 1.5, h = 6);
  }
  for (p = lid_screws()) translate([p.x, p.y, wall - 0.01]) difference() { cylinder(d = 8, h = full.z - wall - 1.5); translate([0, 0, full.z - wall - 9]) cylinder(d = 4, h = 9); }
  for (x = [-9, outer.x + 9 - 0.01]) translate([x, full.y/2, 0]) mount_ear();
}
function lid_screws() = [[wall + 3.4, outer.y + 3], [outer.x - wall - 3.4, outer.y + 3], [wall + 3.4, outer.y + batt.y - 6], [outer.x - wall - 3.4, outer.y + batt.y - 6]];
// The front edge has no room for screws beside the board: two tabs hook into the wall.
function tabs() = [24, outer.x - 36];
module mount_ear() difference() { translate([-9, -10, 0]) cube([18, 20, 4]); translate([x_ear(), 0, -1]) cylinder(d = 5, h = 6); }
function x_ear() = 0;

// Drawn as fitted, outer face up. Board position (bx, by) is at (wall+gap+bx, wall+gap+100-by).
module controller_lid() {
  full = [outer.x, outer.y + batt.y, 3];
  difference() {
    union() {
      rbox(full, 6);
      translate([wall + 0.4, wall + 0.4, -2.5]) difference() { rbox([inner.x - 0.8, full.y - 2*wall - 0.8, 2.6], 4); translate([1.8, 1.8, -1]) rbox([inner.x - 4.4, full.y - 2*wall - 4.4, 5], 3); }
      for (x = tabs()) { translate([x, wall - 1.2, -4.8]) cube([12, 3.4, 1.6]); translate([x, wall + 0.4, -4.8]) cube([12, 1.8, 5]); }
    }
    for (p = lid_screws()) translate([p.x, p.y, 0]) { translate([0, 0, -1]) cylinder(d = 3.4, h = 9); translate([0, 0, 1]) cylinder(d1 = 3.4, d2 = 7.4, h = 2.01); translate([0, 0, -5]) cylinder(d = 10, h = 5); }
    translate([0, outer.y - wall - 4.5, -6]) cube([outer.x, wall + 9, 6]);               // clears the partition and its corners
    translate([56, 62, -1]) cube([26, 15, 9]);                                              // OLED window
    for (x = [59, 65, 71]) translate([x, 36.4, -1]) cylinder(d = 2.2, h = 9);              // buzzer
    for (x = [34.9, 38.4]) translate([x, 31.1, -1]) cylinder(d = 2.6, h = 9);              // status lights
    translate([19.65, 28.1, -1]) cylinder(d = 7, h = 9);                                    // tare button
    translate([23, outer.y - 2, -4]) cube([62, 42, 5.8]);                                   // thin skin over the RFID antenna
    translate([23, outer.y - 2, 2.5]) difference() { cube([62, 42, 1]); translate([1.2, 1.2, -1]) cube([59.6, 39.6, 3]); }
    translate([outer.x/2, 88, 2.4]) linear_extrude(1) text("StockSense", size = 9, halign = "center", font = "Noto Sans:style=Bold");
  }
}

module bar_bolts(h, d4, d5) for (i = [0:3]) translate([bar_holes[i].x, 0, -1]) cylinder(d = i < 2 ? d4 : d5, h = h);

module platform_base() {
  w = plate.x - 14; d = plate.y - 14;
  difference() {
    union() {
      translate([-w/2, -d/2, 0]) rbox([w, d, 5], 8);
      translate([-bar.x/2 - 2, -12, 0]) cube([27, 24, 8]);           // fixed end of the cell
      for (a = [-1, 1]) translate([0, a * 30, 2.5]) cube([w - 10, 4, 5], center = true); // ribs
      for (a = [-1, 1]) translate([a * 70, 0, 2.5]) cube([4, d - 10, 5], center = true);
      // overload stops: the platform lands on these before the cell bends too far
      for (x = [-1, 1], y = [-1, 1]) translate([x * (w/2 - 16), y * (d/2 - 16), 0]) cylinder(d = 14, h = 8 + bar.z + 4 - travel);
    }
    translate([-bar.x/2, 0, 0]) translate([bar.x/2, 0, 0]) for (i = [0, 1]) translate([bar_holes[i].x, 0, -1]) { cylinder(d = 4.4, h = 20); cylinder(d = 8.5, h = 5); }
    for (x = [-1, 1], y = [-1, 1]) translate([x * (w/2 - 16), y * (d/2 - 16), -1]) cylinder(d = 12.5, h = 3); // rubber feet damp floor vibration
    translate([-w/2 - 1, -3, 2]) cube([20, 6, 4]);                                         // cable exit
  }
}

module platform_top() {  // z = 0 is the top of the load cell
  difference() {
    union() {
      translate([-plate.x/2, -plate.y/2, 4]) rbox([plate.x, plate.y, 4], 10);
      translate([13, -12, 0]) cube([29, 24, 5]);                     // free end of the cell
      for (a = [-1, 1]) translate([0, a * 32, 4.5]) cube([plate.x - 20, 4, 7], center = true);
      // skirt keeps dust and splashes off the cell
      translate([-plate.x/2, -plate.y/2, -14]) difference() { rbox([plate.x, plate.y, 20], 10); translate([2, 2, -1]) rbox([plate.x - 4, plate.y - 4, 22], 8); }
      // rim locates the bin
      translate([-plate.x/2, -plate.y/2, 8]) difference() { rbox([plate.x, plate.y, 4], 10); translate([4, 4, -1]) rbox([plate.x - 8, plate.y - 8, 6], 7); }
    }
    for (i = [2, 3]) translate([bar_holes[i].x, 0, -1]) { cylinder(d = 5.4, h = 20); translate([0, 0, 5]) cylinder(d = 10.5, h = 20); }
  }
}

module load_cell() color("silver") difference() {
  translate([-bar.x/2, -bar.y/2, 0]) cube(bar);
  for (x = [-4, 4]) translate([x, 10, bar.z/2]) rotate([90, 0, 0]) cylinder(d = 9, h = 20);
  bar_bolts(20, 4, 5);
}

if (part == "controller_base") controller_base();
else if (part == "controller_lid") rotate([180, 0, 0]) controller_lid();  // outer face on the print bed
else if (part == "platform_base") platform_base();
else if (part == "platform_top") platform_top();
else {
  color("#dfe6ea") controller_base();
  color("#1d6a70") translate([wall + gap, wall + gap, wall + standoff]) cube(pcb);
  color("#0b6b72") translate([0, 0, outer.z + 30]) controller_lid();
  translate([260, 80, 0]) { color("#dfe6ea") platform_base(); translate([0, 0, 8]) load_cell(); color("#0b6b72") translate([0, 0, 8 + bar.z + 30]) platform_top(); }
}
