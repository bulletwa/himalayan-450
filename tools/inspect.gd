extends SceneTree
# Drives the real app and photographs it, so that faults are seen rather than assumed.
#
#   ~/Applications/Godot.app/Contents/MacOS/Godot --path godot --resolution 1600x900 --script ../tools/inspect.gd -- <folder> [set ...]
#
# Sets: ride (launch, braking, bumps, corner, rough track, crash), jump, views (all round, close, explode,
# cutaway), travel (full suspension travel and lock), bodies (the same, each moving body in its own colour),
# systems (every system on its own). No set means all of them. Pictures hold the maker's model: keep private.

const DT := 1.0 / 120.0
const RIDES := {"launch": 3, "brake": 3, "bumps": 3, "corner": 2, "rough": 2, "crash": 1, "jump": 4}

var out := ""
var main: Node
var queue: Array = []  # [name, Callable that sets the picture up, frames to wait]
var wait := 0
var current := ""
var frames := 0
var lean := 0.0
var run := {}


func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	out = args[0]
	main = load("res://main.tscn").instantiate()
	root.add_child(main)


func _plan() -> void:
	var sets := Array(OS.get_cmdline_user_args()).slice(1)
	if sets.is_empty():
		sets = ["ride", "jump", "views", "travel", "bodies", "systems", "clicks", "cameras"]
	main.set_physics_process(false)
	for set_name in sets:
		match set_name:
			"ride":
				for name in ["launch", "brake", "bumps", "corner", "rough", "crash"]:
					_plan_ride(name)
			"jump": _plan_ride("jump")
			"views": _plan_views()
			"travel": _plan_travel(false)
			"bodies": _plan_travel(true)
			"systems": _plan_systems()
			"clicks": _plan_clicks()
			"cameras": _plan_cameras()


# --- every manoeuvre in every camera view ------------------------------------

func _plan_cameras() -> void:
	for moment in [["stop", "stop", 0], ["launch", "launch", 1], ["brake_front_rear", "brake", 1], ["stopped_after_braking", "brake_stop", 0],
			["turn", "corner", 1], ["jump_takeoff", "jump", 0], ["jump_air", "jump", 1], ["jump_land", "jump", 3], ["crash", "crash", 0]]:
		queue.append(["", _ride_moment.bind(moment[1], moment[2]), 2])
		for preset in 4:
			queue.append(["cam_%s_%s" % [moment[0], ["chase", "side", "front", "handlebar"][preset]], _camera.bind(preset), 4])


func _ride_moment(name: String, i: int) -> void:
	match name:
		"stop":
			_ride_to("launch", 0)
			main.sim.reset(3)
		"brake_stop":
			_ride_to("brake", 0)
			var steps := 0
			while main.sim.telemetry().speed > 0.5 and steps < 120 * 20:
				_step("brake")
				steps += 1
		_:
			for j in i + 1:
				if j == 0 or name != "crash":
					_ride_to(name, j)
	if name == "crash":  # let the bike and the rider come to rest
		for n in 300:
			_step("crash")
			main._place(DT * 2.0, false)
	for n in 120:
		main._place(DT, false)


func _camera(preset: int) -> void:
	main.view.preset = preset
	main.view.reset()
	for n in 90:
		main._place(DT, false)


# --- clicking ----------------------------------------------------------------

func _plan_clicks() -> void:
	queue.append(["", _garage.bind(1.5708, 0.12, 4.0), 30])
	queue.append(["", _click_grid, 2])


# Clicks on a grid, against the true front-most surface found without the app's own picking.
func _click_grid() -> void:
	var cam: Camera3D = main.camera
	var model = main.model
	var tri := {}
	var total := 0
	var wrong := 0
	var size := root.get_visible_rect().size
	for yaw in [1.5708, -1.5708, 2.4]:
		main.view.orbit = Vector2(yaw, 0.12)
		main._garage_frame(0.016)
		for gx in 32:
			for gy in 20:
				var at := Vector2(size.x * (0.2 + 0.6 * gx / 31.0), size.y * (0.12 + 0.76 * gy / 19.0))
				var from := cam.project_ray_origin(at)
				var dir := cam.project_ray_normal(at)
				var best = null
				var near := INF
				for item in model.items:
					var node: MeshInstance3D = item.node
					if not node.visible or item.get("graphic", false):
						continue
					var inv := node.global_transform.affine_inverse()
					var a: Vector3 = inv * from
					var b: Vector3 = (inv.basis * dir).normalized()
					if node.mesh.get_aabb().grow(0.003).intersects_ray(a, b) == null:
						continue
					if not tri.has(node):
						tri[node] = node.mesh.generate_triangle_mesh()
					var hit: Dictionary = tri[node].intersect_ray(a, b)
					if hit.is_empty():
						continue
					var d: float = from.distance_to(node.global_transform * hit.position)
					if d < near:
						near = d
						best = item
				if best == null:
					continue
				total += 1
				var got: Dictionary = model.pick(from, dir)
				if got.is_empty() or not (got in model.copies(best)):
					wrong += 1
					if wrong <= 8:
						print("  pointed at %s (%s), got %s" % [best.info.name, best.info.group, got.get("info", {}).get("name", "nothing")])
	print("clicks on the bike %d, wrong part %d (%.1f%%)" % [total, wrong, 100.0 * wrong / maxi(total, 1)])


# --- riding ------------------------------------------------------------------

func _plan_ride(name: String) -> void:
	for i in RIDES[name]:
		var tag := "%s%d" % [name, i]
		queue.append([tag + "_app", _ride_to.bind(name, i), 3])
		for side in ["left", "right", "wheel"]:
			queue.append([tag + "_" + side, _look_at_ridden.bind(side), 3])


func _x() -> float:
	return main.sim.transforms()[0].origin.x


func _z() -> float:
	return -main.sim.transforms()[0].origin.z


# One physics step with the throttle, brakes and lean this ride asks for.
func _step(name: String) -> void:
	var sim = main.sim
	var t: float = sim.telemetry().time
	var v: float = sim.telemetry().speed
	var gas := 1.0
	var front := 0.0
	var rear := 0.0
	var lane := 0.0
	var steer_to_lane := false
	match name:
		"brake":
			if _z() > 45.0 or run.braking:
				if not run.braking:
					run.braking = true
					run.t0 = t
				gas = 0.0
				front = 1.0
				rear = 0.6
		"bumps":
			gas = 1.0 if v < 55.0 else 0.15
		"rough":
			lane = -10.0
			steer_to_lane = true
			gas = 1.0 if v < 45.0 else 0.2
		"jump":
			lane = 11.0
			steer_to_lane = true
			gas = 1.0 if v < (45.0 if _z() < 34.0 else 65.0) else 0.15
		"corner":
			gas = 1.0 if v < 60.0 else 0.25
		"crash":
			gas = 1.0 if t < 5.0 else 0.0
			front = 0.0 if t < 5.0 else 1.0
	var want := 0.0
	if steer_to_lane:
		want = clampf(0.09 * (lane - _x()) + 1.6 * sim.transforms()[0].basis.z.x, -0.6, 0.6)
	elif name == "corner" and t > 5.0:
		want = 0.55
	elif name == "crash" and t > 5.0:
		want = 0.7
	lean = move_toward(lean, want, DT * 1.2)
	sim.advance(DT, gas, front, rear, lean, true, true)


func _due(name: String, i: int) -> bool:
	var t: float = main.sim.telemetry().time
	match name:
		"launch": return t >= [0.4, 1.2, 2.5][i]
		"brake": return run.braking and t - run.t0 >= [0.25, 0.8, 1.8][i]
		"bumps": return _z() >= [60.1, 68.3, 76.5][i]
		"jump": return _z() >= [44.0, 47.0, 49.0, 52.0][i]
		"corner": return t >= [6.5, 7.8][i]
		"rough": return _z() >= [50.0, 80.0][i]
		"crash": return main.sim.crashed() or t >= 9.0
	return true


func _ride_to(name: String, i: int) -> void:
	if i == 0:
		if main.garage:
			main._set_garage(false)
		main.sim.reset(3)
		lean = 0.0
		run = {"braking": false, "t0": 0.0}
	var steps := 0
	while not _due(name, i) and steps < 120 * 25:
		_step(name)
		steps += 1
		if main.sim.crashed() and name != "crash":
			break
	main._place(DT, true)
	var p: Array = main.sim.transforms()
	var tele: Dictionary = main.sim.telemetry()
	print("%s%d  v %.0f km/h  pitch %.1f  lean %.0f  fork %.0f mm  rear %.0f mm  crashed %s" % [name, i, tele.speed, tele.pitch, tele.roll, tele.fork, tele.rear, main.sim.crashed()])
	main.dash.visible = true


func _look_at_ridden(side: String) -> void:
	var frame: Transform3D = main.parts[0].global_transform
	var across := Vector3(frame.basis.x.x, 0, frame.basis.x.z).normalized()
	var at: Vector3 = frame.origin + frame.basis * Vector3(0, 0.65, -0.75)
	var from := at + across * (2.6 if side == "right" else -2.6) + Vector3(0, 0.15, 0)
	if side == "wheel":
		at = main.parts[4].global_transform.origin
		from = at - across * 1.25 + Vector3(0.0, 0.2, -0.5)
	_look(at, from, 42.0)


func _look(at: Vector3, from: Vector3, fov: float) -> void:
	main.dash.visible = false
	main.camera.fov = fov
	main.camera.position = from
	main.camera.look_at(at)


# --- garage ------------------------------------------------------------------

func _garage(yaw: float, pitch: float, reach: float, explode := 0.0, cut := false, only := "") -> void:
	if not main.garage:
		main._set_garage(true)
	main.set_process(true)
	main.dash.visible = false
	main.view.pan = Vector3.ZERO
	main.view.orbit = Vector2(yaw, pitch)
	main.view.reach = reach
	main.explode_target = explode
	main.model.explode = explode
	main.model.cut = cut
	main.model.only = only
	main.turning = cut


func _plan_views() -> void:
	for v in [["left", -1.5708, 0.05, 3.6], ["right", 1.5708, 0.05, 3.6], ["front", 3.14159, 0.1, 3.4], ["rear", 0.0, 0.2, 3.4],
			["front34", 2.3, 0.25, 3.4], ["rear34", -0.8, 0.3, 3.4], ["top", 1.5708, 1.35, 3.6], ["below", 1.5708, -0.9, 3.4],
			["close_front", 2.2, 0.1, 1.5], ["close_side", 1.5708, 0.0, 1.6]]:
		queue.append(["g_" + v[0], _garage.bind(v[1], v[2], v[3]), 10])
	queue.append(["g_explode", _garage.bind(1.5708, 0.1, 3.4, 1.0), 20])
	queue.append(["g_cut", _garage.bind(1.5708, 0.05, 3.0, 0.0, true), 40])
	queue.append(["g_cut_engine", _garage.bind(1.5708, 0.02, 1.4, 0.0, true), 40])


# The app's own bodies, pushed to the ends of their travel.
func _pose(fork: float, swing: float, steer: float, coloured: bool) -> void:
	_garage(1.57, 0.05, 3.4)
	main.set_process(false)
	var d: Array = main.design
	var axis: Vector3 = (d[2].basis * Vector3(0, 0.895, 0.446)).normalized()
	var head := Vector3(0, 0.945, -1.23)
	var turn := Basis(axis, steer)
	var steered := Transform3D(turn, head - turn * head)
	for i in 7:
		main.parts[i].global_transform = d[i]
	for i in [2, 3, 4]:
		main.parts[i].global_transform = steered * d[i]
	for i in [3, 4]:
		main.parts[i].global_position += turn * axis * fork
	var pivot := Vector3(0, 0.494, -0.547)
	var arm := Basis(Vector3.RIGHT, -swing)
	var at := Transform3D(arm, pivot - arm * pivot)
	main.parts[5].global_transform = at * d[5]
	main.parts[6].global_position = d[6].origin + (at * d[6].origin - d[6].origin)
	main.model.fork_move = axis * fork
	main.model.update(0.0, swing, 0.0, d[0], d[0])
	if coloured:
		var colours := [Color(0.6, 0.6, 0.6), Color.BLACK, Color(0.1, 0.4, 1.0), Color(1.0, 0.15, 0.1), Color(1.0, 0.85, 0.0), Color(0.1, 0.75, 0.2), Color(0.85, 0.2, 0.9)]
		for item in main.model.items:
			var m := StandardMaterial3D.new()
			m.albedo_color = colours[main.parts.find(item.node.get_parent())]
			item.node.material_override = m
			item.erase("sliced")


func _pose_view(pose: Array, centre: Vector3, offset: Vector3, coloured: bool) -> void:
	_pose(pose[0], pose[1], pose[2], coloured)
	_look(centre, centre + offset, 36.0)


func _plan_travel(coloured: bool) -> void:
	var kind := "body" if coloured else "travel"
	for p in [["rest", [0.0, 0.0, 0.0]], ["squat", [0.175, 0.22, 0.0]], ["steer", [0.0, 0.0, 0.6]]]:
		for v in [["left", Vector3(0, 0.55, -0.75), Vector3(-2.6, 0.2, 0)], ["right", Vector3(0, 0.55, -0.75), Vector3(2.6, 0.2, 0)],
				["front", Vector3(0, 0.45, -1.45), Vector3(-1.3, 0.3, -1.2)], ["rear", Vector3(0, 0.45, -0.1), Vector3(1.3, 0.3, 1.2)]]:
			queue.append(["%s_%s_%s" % [kind, p[0], v[0]], _pose_view.bind(p[1], v[1], v[2], coloured), 6])


func _plan_systems() -> void:
	for name in main.model.groups:
		queue.append(["system_" + String(name).replace(" ", "_"), _garage.bind(1.5708, 0.08, 3.6, 0.0, false, name), 4])


func _process(_delta: float) -> bool:
	frames += 1
	if frames < 10:
		return false
	if frames == 10:
		DirAccess.make_dir_recursive_absolute(out)
		_plan()
		return false
	if wait > 0:
		wait -= 1
		if wait == 0 and current != "":
			root.get_texture().get_image().save_png("%s/%s.png" % [out, current])
		return false
	if queue.is_empty():
		return true
	var next: Array = queue.pop_front()
	current = next[0]
	next[1].call()
	wait = next[2]
	return false
