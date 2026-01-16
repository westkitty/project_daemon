extends Control

@onready var log_label = $TerminalOverlay/Log
@onready var input_line = $TerminalOverlay/InputLine
@onready var status_label = $Status

var websocket = WebSocketPeer.new()
var server_url = "http://localhost:8666"
var ws_url = "ws://localhost:8666/ws?device_name=macbook_air"

var telemetry_timer = 0.0
var telemetry_interval = 30.0 # Send every 30s

func _ready():
	input_line.text_submitted.connect(_on_input_submitted)
	if has_node("CallHereButton"):
		get_node("CallHereButton").pressed.connect(_on_call_here_pressed)
	_connect_to_ws()

func _process(_delta):
	websocket.poll()
	var state = websocket.get_ready_state()
	if state == WebSocketPeer.STATE_OPEN:
		status_label.text = "CONNECTED"
		while websocket.get_available_packet_count() > 0:
			_on_ws_packet(websocket.get_packet().get_string_from_utf8())
		
		# Telemetry loop
		telemetry_timer += _delta
		if telemetry_timer >= telemetry_interval:
			_send_telemetry()
			telemetry_timer = 0.0
	elif state == WebSocketPeer.STATE_CLOSED:
		status_label.text = "DISCONNECTED"

func _connect_to_ws():
	var err = websocket.connect_to_url(ws_url)
	if err != OK:
		log_message("[color=red]SYSTEM:[/color] Failed to initiate WS connection.")

func _on_ws_packet(data_str):
	var json = JSON.new()
	var error = json.parse(data_str)
	if error == OK:
		var data = json.data
		if data.has("type"):
			match data["type"]:
				"presence":
					log_message("[color=blue]PRESENCE:[/color] Daemon is at " + data["location"])
				"fx_trigger":
					_handle_fx(data["fx"])

func _handle_fx(fx):
	match fx["type"]:
		"glitch":
			_do_glitch(fx.get("intensity", 0.5))
		"shake":
			_do_shake(fx.get("intensity", 0.5))
		"glow":
			_do_glow(fx.get("color", "blue"))

func _do_glitch(intensity):
	log_message("[color=purple]FX:[/color] Fragmenting...")
	# Placeholder: flicker opacity
	var tween = create_tween()
	tween.tween_property($DaemonSprite, "modulate:a", 0.2, 0.05)
	tween.tween_property($DaemonSprite, "modulate:a", 1.0, 0.05)
	tween.set_loops(int(intensity * 5))

func _do_shake(intensity):
	var original_pos = $DaemonSprite.position
	var tween = create_tween()
	for i in range(5):
		var offset = Vector2(randf_range(-10, 10), randf_range(-10, 10)) * intensity
		tween.tween_property($DaemonSprite, "position", original_pos + offset, 0.05)
	tween.tween_property($DaemonSprite, "position", original_pos, 0.05)

func _do_glow(color_name):
	var color = Color.BLUE if color_name == "blue" else Color.WHITE
	var tween = create_tween()
	tween.tween_property($DaemonSprite, "modulate", color, 0.2)
	tween.tween_property($DaemonSprite, "modulate", Color.WHITE, 0.2)

func _send_telemetry():
	var data = {
		"type": "telemetry",
		"data": {
			"device_name": "macbook_air",
			"battery_level": 0.8, # Placeholder
			"is_charging": true,
			"user_idle_time": 0,
			"foreground_app": "Godot"
		}
	}
	websocket.send_text(JSON.stringify(data))

func _on_input_submitted(text: String):
	if text.is_empty(): return
	input_line.clear()
	log_message("[color=gray]YOU:[/color] " + text)
	_send_say(text)

func _on_call_here_pressed():
	var http_request = HTTPRequest.new()
	add_child(http_request)
	http_request.request_completed.connect(_on_cast_completed.bind(http_request))
	
	var body = JSON.stringify({
		"device_name": "macbook_air"
	})
	
	http_request.request(
		server_url + "/cast", 
		["Content-Type: application/json"], 
		HTTPClient.METHOD_POST, 
		body
	)
	log_message("[color=yellow]SYSTEM:[/color] Calling daemon to this vessel...")

func _on_cast_completed(_result, response_code, _headers, body, http_request):
	remove_child(http_request)
	http_request.queue_free()
	if response_code == 200:
		log_message("[color=green]SYSTEM:[/color] Daemon has arrived.")
	else:
		log_message("[color=red]ERROR:[/color] Cast failed.")

func _send_say(message: String):
	var http_request = HTTPRequest.new()
	add_child(http_request)
	http_request.request_completed.connect(_on_say_completed.bind(http_request))
	
	var body = JSON.stringify({
		"message": message,
		"device_name": "macbook_air"
	})
	
	var error = http_request.request(
		server_url + "/say", 
		["Content-Type: application/json"], 
		HTTPClient.METHOD_POST, 
		body
	)
	
	if error != OK:
		log_message("[color=red]ERROR:[/color] Could not send message.")

func _on_say_completed(_result, response_code, _headers, body, http_request):
	remove_child(http_request)
	http_request.queue_free()
	
	if response_code == 200:
		var json = JSON.new()
		json.parse(body.get_string_from_utf8())
		var response = json.data
		log_message("[color=green]DAEMON:[/color] " + response["response"])
	else:
		log_message("[color=red]ERROR:[/color] Server returned " + str(response_code))

func log_message(text: String):
	log_label.text += "\n" + text
	# Logic to scroll down can be added here
