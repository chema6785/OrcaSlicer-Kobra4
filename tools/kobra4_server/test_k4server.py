"""Tests for the pure parts of the Kobra 4 server mode: python -m unittest test_k4server (no network needed)."""

import json
import os
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import anycubic_cloud as ac  # noqa: E402
import slicing  # noqa: E402
import homeassist  # noqa: E402

homeassist.find_local = lambda timeout=1.5: ""  # a real Spoolman on this PC must not change the tests
import orca_bridge  # noqa: E402
ORCA_GCODES = orca_bridge.gcode_files
orca_bridge.gcode_files = lambda: []  # nor what is sliced in a real OrcaSlicer


class CloudHelpers(unittest.TestCase):
    def test_signature_matches_cpp_formula(self):
        import hashlib
        h = ac.request_headers(False, "tok", 1700000000000, "n-1")
        expected = hashlib.md5((ac.APP_ID + "1700000000000" + "V3.0.0" + ac.APP_SECRET + "n-1" + ac.APP_ID).encode()).hexdigest()
        self.assertEqual(h["Xx-Signature"], expected)
        self.assertEqual(h["Xx-Device-Type"], "pcf")
        self.assertEqual(h["XX-Token"], "tok")
        self.assertNotIn("Origin", h)
        w = ac.request_headers(True, "", 1, "n")
        self.assertEqual(w["Xx-Device-Type"], "web")
        self.assertEqual(w["Origin"], ac.AUTH_ORIGIN)
        self.assertNotIn("XX-Token", w)

    def test_parse_response(self):
        self.assertEqual(ac.parse_response('{"code":1,"data":{"a":1}}'), {"a": 1})
        with self.assertRaisesRegex(ac.CloudError, "No slicer found"):
            ac.parse_response('{"code":0,"msg":"No slicer found","data":null}')

    def test_ace_slots_single_unit_object(self):
        info = {"multi_color_box": {"slots": [
            {"index": 0, "type": "PLA", "color": [255, 0, 0], "edit_status": 1},
            {"index": 1, "type": "PETG", "color": [0, 0, 255], "edit_status": 2}]}}
        slots = ac.parse_ace_slots(info)
        self.assertEqual([(s.index, s.loaded, s.material_type) for s in slots], [(0, True, "PLA"), (1, False, "PETG")])

    def test_auto_mapping_picks_closest_colour_of_same_material(self):
        slots = [ac.AceSlot(0, True, "PLA", [255, 255, 255]), ac.AceSlot(1, True, "PLA", [10, 10, 10]),
                 ac.AceSlot(2, True, "PETG", [0, 0, 0])]
        paint = [{"paint_index": 0, "paint_color": [0, 0, 0], "material_type": "PLA"}]
        m = ac.auto_slot_mapping(paint, slots)
        self.assertEqual(m[0]["ams_index"], 1)
        m = ac.auto_slot_mapping(paint, slots, prefer_colour=[250, 250, 250])
        self.assertEqual(m[0]["ams_index"], 0)
        m = ac.auto_slot_mapping(paint, slots, prefer_slot=2)
        self.assertEqual(m[0]["ams_index"], 2)

    def test_auto_mapping_fails_without_material(self):
        slots = [ac.AceSlot(0, True, "PLA", [0, 0, 0]), ac.AceSlot(1, False, "PETG", [0, 0, 0])]
        with self.assertRaisesRegex(ac.CloudError, "PETG"):
            ac.auto_slot_mapping([{"paint_index": 0, "paint_color": [0, 0, 0], "material_type": "PETG"}], slots)

    def test_start_print_order(self):
        o = ac.start_print_order("123", 9, [{"paint_index": 0, "ams_index": 2, "material_type": "PLA",
                                             "paint_color": [1, 2, 3], "ams_color": [4, 5, 6]}], True)
        self.assertEqual(o["printer_id"], 123)
        self.assertEqual(o["data"]["file_id"], 9)
        self.assertEqual(o["data"]["task_settings"]["camera_timelapse"], 1)
        self.assertTrue(o["ams_info"]["use_ams"])
        self.assertIsNone(ac.start_print_order("123", 9, [])["ams_info"])
        self.assertEqual(o["data"]["task_settings"]["auto_leveling"], 0)
        self.assertEqual(ac.start_print_order("1", 2, [], auto_leveling=True)["data"]["task_settings"]["auto_leveling"], 1)
        self.assertEqual((o["data"]["task_settings"]["vibration_compensation"], o["data"]["task_settings"]["flow_calibration"]),
                         (0, 0))

    def test_start_print_passes_every_choice(self):
        client, sent = ac.Client("t"), []
        client.send_order = sent.append
        for vibration, flow in ((True, False), (False, True)):
            client.start_print("1", 2, [], vibration_compensation=vibration, flow_calibration=flow)
            self.assertEqual(sent[-1]["data"]["task_settings"],
                             {"ai_detect": 0, "camera_timelapse": 0, "auto_leveling": 0,
                              "vibration_compensation": int(vibration), "flow_calibration": int(flow)})

    def test_statistics_block(self):
        gcode = ["; estimated printing time (normal mode) = 1h 2m 3s\n", "; total layers count = 50\n",
                 "; total filament used [g] = 12.34\n", "; max_z_height: 10.00\n", "M83\n",
                 "G1 X10 Y20 F3000\n", "G1 X30 Y20 E1.5\n", "G1 X30 Y60 E1.0\n", "G1 X10 Y60 E1.0\n", "G0 X200 Y200\n"]
        block = ac.statistics_block(gcode)
        self.assertIn("; print_time = 1h 2m 3s", block)
        self.assertIn("; model_size = 20.00,40.00,10.00", block)
        self.assertIn("; total_layers = 50", block)
        self.assertIn("; used_filament = 12.34", block)
        self.assertEqual(ac.statistics_block(gcode + ["; statistics = begin\n"]), "")
        self.assertEqual(ac.statistics_block(["G1 X1 E1\n"]), "")

    def test_read_paint_info(self):
        lines = ['; paint_info = [{"paint_index":0,"paint_color":[1,2,3],"material_type":"PLA"}]\n']
        self.assertEqual(ac.read_paint_info(lines)[0]["material_type"], "PLA")


class Presets(unittest.TestCase):
    def test_flatten_follows_inherits(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "process"))
            for name, data in {"base": {"name": "base", "a": "1", "b": "1"},
                               "mid": {"name": "mid", "inherits": "base", "b": "2"},
                               "top": {"name": "top", "inherits": "mid", "c": "3"}}.items():
                with open(os.path.join(d, "process", name + ".json"), "w") as f:
                    json.dump(data, f)
            flat = slicing.flatten_preset("top", slicing.index_presets(d))
            self.assertEqual((flat["a"], flat["b"], flat["c"], flat["name"]), ("1", "2", "3", "top"))
            self.assertNotIn("inherits", flat)
            with self.assertRaises(slicing.SliceError):
                slicing.flatten_preset("missing", {})


class PhoneChoices(unittest.TestCase):
    def setUp(self):
        import k4server
        import autodetect as ad
        self.k = k4server
        self.cfg = {"recipes": ad.DEFAULT_RECIPES, "auto_leveling": True}

    def test_custom_choices(self):
        r = self.k.resolve_recipe(self.cfg, {"printer": "Anycubic Kobra 4 0.6 nozzle", "slot": "3", "supports": "tree",
                                             "infill": "35", "brim": "no", "scale": "150", "level": False})
        self.assertEqual(r["process"], "0.20mm Standard @Anycubic Kobra 4 0.6 nozzle")
        self.assertEqual((r["filament"], r["slot"], r["enable_support"], r["support_type"]), ("auto", 3, "1", "tree(auto)"))
        self.assertEqual((r["sparse_infill_density"], r["brim_type"], r["scale"], r["auto_leveling"]),
                         ("35%", "no_brim", 1.5, False))
        self.assertNotIn("flow_calibration", r)
        r = self.k.resolve_recipe(self.cfg, {"vibration": True, "flow": False})
        self.assertEqual((r["vibration_compensation"], r["flow_calibration"]), (True, False))

    def test_recipe_shortcut_keeps_its_presets(self):
        r = self.k.resolve_recipe(self.cfg, {"recipe": "PETG 0.4 resistente", "slot": "auto", "scale": "100"})
        self.assertEqual(r["filament"], "Anycubic PETG @Anycubic Kobra 4 0.4 nozzle")
        self.assertEqual(r["sparse_infill_density"], "40%")
        self.assertNotIn("slot", r)
        self.assertNotIn("scale", r)
        self.assertTrue(r["auto_leveling"])


class Progress(unittest.TestCase):
    def test_latest_job_and_order(self):
        projects = [{"id": 1, "printer_id": 7, "print_status": 2},
                    {"id": 900, "printer_id": 42, "gcode_name": "a.gcode", "print_status": 1, "pause": 1, "progress": 37,
                     "remain_time": 83, "settings": json.dumps({"curr_layer": 40, "total_layers": 120})}]
        job = ac.latest_job(projects, "42")
        self.assertEqual((job["id"], job["paused"], job["progress"], job["layer"], job["total_layers"]),
                         ("900", True, 37, 40, 120))
        self.assertIsNone(ac.latest_job(projects, "5"))
        self.assertEqual(ac.job_order("42", "900", "stop"), {"order_id": 4, "printer_id": 42, "project_id": 900,
                                                            "data": None, "ams_info": None, "settings": None})

    def test_ace_orders_and_camera(self):
        info = {"multi_color_box": [{"id": 0, "temp": 31, "humidity": 38,
                                     "drying_status": {"status": 1, "target_temp": 45, "duration": 240, "remain_time": 95}}]}
        unit = ac.parse_ace_units(info)[0]
        self.assertEqual((unit["humidity"], unit["drying"], unit["dry_temp"], unit["dry_remain"]), (38, True, 45, 95))
        off = ac.parse_ace_units(info, online=False)[0]  # printer off: the cloud's last "drying" is stale
        self.assertEqual((off["id"], off["humidity"], off["temp"], off["drying"], off["offline"]), (0, -1, -1, False, True))
        self.assertEqual(ac.ace_drying_order("42", 0, 55, 240)["data"]["multi_color_box"][0]["drying_status"],
                         {"duration": 240, "remain_time": None, "status": 1, "target_temp": 55})
        self.assertEqual(ac.ace_slot_order("42", 0, 2, "PETG", [255, 136, 0])["data"]["multi_color_box"][0]["slots"],
                         [{"index": 2, "type": "PETG", "color": [255, 136, 0]}])
        self.assertEqual(ac.camera_open_order("42"), {"order_id": 1001, "printer_id": 42, "shengwang_rtc_support": True})
        agora = {"appid": "a", "channel": "c", "rtc_token": "t", "client_uid": 1, "encryption_mode": "m",
                 "encryption_key": "k", "encryption_kdf_salt": "s"}
        self.assertEqual(ac.camera_session({"shengwang": agora}), agora)
        self.assertIsNone(ac.camera_session({"shengwang": dict(agora, rtc_token=None)}))
        self.assertEqual(ac.project_summary({"gcode_name": "a.gcode", "print_status": 2, "print_time": 42})["name"], "a")

    def test_cloud_files(self):
        f = ac.file_summary({"id": 5, "old_filename": "a.gcode", "size": 10, "thumbnail": "https://t", "url": "http://x"})
        self.assertEqual((f["id"], f["name"], f["printable"], f["thumbnail"]), (5, "a", True, "https://t") if False else (5, "a.gcode", True, "https://t"))
        self.assertNotIn("url", f)
        self.assertFalse(ac.file_summary({"id": 6, "old_filename": "b.stl"})["printable"])
        self.assertEqual(ac.start_print_order("1", 5, [], delete_after=False)["data"]["is_delete_file"], 0)

    def test_project_filaments(self):
        import zipfile
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "m.3mf")
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("Metadata/project_settings.config",
                           json.dumps({"filament_colour": ["#FFFFFF", "#C80000"], "filament_type": ["PLA", "PETG"]}))
            self.assertEqual(slicing.project_filaments(path), [{"type": "PLA", "colour": "#FFFFFF"},
                                                               {"type": "PETG", "colour": "#C80000"}])
            self.assertEqual(slicing.project_filaments(os.path.join(d, "x.stl")), [])

    def test_share_form(self):
        import k4server
        body = (b"--B\r\nContent-Disposition: form-data; name=\"file\"; filename=\"a.stl\"\r\n\r\nsolid x\r\n"
                b"--B\r\nContent-Disposition: form-data; name=\"text\"\r\n\r\nhola\r\n--B--\r\n")
        form = k4server.parse_multipart("multipart/form-data; boundary=B", body)
        self.assertEqual(form["file"], ("a.stl", b"solid x"))
        self.assertEqual(form["text"], "hola")


class AllSettings(unittest.TestCase):
    def test_schema_and_overrides(self):
        schema = slicing.settings_schema()
        self.assertGreater(len(schema["options"]), 300)
        self.assertEqual(schema["options"]["wall_loops"]["kind"], "process")
        self.assertEqual(schema["options"]["nozzle_temperature"]["kind"], "filament")
        self.assertTrue(any(v == "aligned" for v, _ in schema["options"]["seam_position"]["enum"]))
        process, filament = {"wall_loops": "2", "ironing_type": "no ironing"}, {"nozzle_temperature": ["220", "220"]}
        changes = {"wall_loops": "5", "nozzle_temperature": "230", "ironing_type": "top", "unknown": "1"}
        slicing.apply_overrides(process, changes, "process")
        slicing.apply_overrides(filament, changes, "filament")
        self.assertEqual(process, {"wall_loops": "5", "ironing_type": "top"})
        self.assertEqual(filament, {"nozzle_temperature": ["230", "230"]})

    def test_sanitize(self):
        preset = {"filament_flush_temp": ["nil"], "filament_z_hop": ["nil", "0.4"], "retraction_distances_when_cut": ["0"],
                  "layer_height": "0.2", "sparse_infill_density": "15%"}
        dropped = slicing.sanitize(preset)
        self.assertEqual(sorted(dropped), ["filament_flush_temp", "retraction_distances_when_cut"])
        self.assertEqual(preset, {"filament_z_hop": ["0.4", "0.4"], "layer_height": "0.2", "sparse_infill_density": "15%"})

    def test_zip(self):
        import zipfile
        import k4server
        with tempfile.TemporaryDirectory() as d:
            one, two = os.path.join(d, "one.zip"), os.path.join(d, "two.zip")
            with zipfile.ZipFile(one, "w") as z:
                z.writestr("dir/part.stl", "solid x")
                z.writestr("readme.txt", "x")
            with zipfile.ZipFile(two, "w") as z:
                z.writestr("a.stl", "solid a")
                z.writestr("b.3mf", "x")
                z.writestr("__MACOSX/a.stl", "x")
            self.assertEqual(os.path.basename(k4server.model_from(one)), "part.stl")
            with self.assertRaises(k4server.NeedChoice) as ctx:
                k4server.model_from(two)
            self.assertEqual(ctx.exception.names, ["a.stl", "b.3mf"])
            self.assertEqual(os.path.basename(k4server.model_from(two, "b.3mf")), "b.3mf")
            import slicing
            self.assertEqual(slicing.read_from_zip(two, "a.stl"), b"solid a")
            with self.assertRaises(slicing.SliceError):
                slicing.read_from_zip(two, "readme.txt")
            three = os.path.join(d, "three.zip")  # same name in two folders: two different files
            with zipfile.ZipFile(three, "w") as z:
                z.writestr("x/p.stl", "solid 1")
                z.writestr("y/p.stl", "solid 2")
            a, b = slicing.extract_from_zip(three, "x/p.stl"), slicing.extract_from_zip(three, "y/p.stl")
            self.assertNotEqual(a, b)
            self.assertEqual(open(b).read(), "solid 2")


class Preview(unittest.TestCase):
    GCODE = ["; HEADER_BLOCK_START", "; HEADER_BLOCK_END", "", "M83", "G1 Z0.2", "G1 X0 Y0", "G1 X20 Y0 E1",
             "G1 X20 Y20 E1", "G1 Z0.4", "G1 X0 Y20 E1", "; filament_colour = #C80000"]

    def test_segments_and_colour(self):
        import preview
        self.assertEqual(len(preview._segments(self.GCODE)), 3)
        self.assertEqual(preview._colours(self.GCODE), [(200, 0, 0)])

    def test_thumbnail_goes_after_header(self):
        import preview
        try:
            import PIL  # noqa: F401
        except ImportError:
            self.skipTest("Pillow not installed")
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "a.gcode")
            with open(path, "w") as f:
                f.write("\n".join(self.GCODE) + "\n")
            self.assertTrue(preview.add_to_gcode(path, self.GCODE))
            with open(path) as f:
                text = f.read()
            self.assertLess(text.index("; HEADER_BLOCK_END"), text.index("; thumbnail begin 230x110"))
            self.assertLess(text.index("; THUMBNAIL_BLOCK_END"), text.index("M83"))
            self.assertFalse(preview.add_to_gcode(path, text.splitlines()))


class AutoDetect(unittest.TestCase):
    def test_token_prefers_kobra4_preset(self):
        import autodetect as ad
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "uid", "machine"))
            for name, data in {"other": {"name": "x", "inherits": "Bambu", "printhost_apikey": "o" * 30},
                               "k4": {"name": "y", "inherits": "Anycubic Kobra 4 0.4 nozzle",
                                      "printhost_apikey": "k" * 30, "print_host": "anycubic"},
                               "empty": {"name": "z", "inherits": "Anycubic Kobra 4 0.4 nozzle"}}.items():
                with open(os.path.join(d, "uid", "machine", name + ".json"), "w") as f:
                    json.dump(data, f)
            self.assertEqual(ad.token_from_presets(d), ("k" * 30, "anycubic"))
            self.assertEqual(ad.token_from_presets(os.path.join(d, "none")), ("", ""))

    def test_default_recipes_match_example(self):
        import autodetect as ad
        with open(os.path.join(os.path.dirname(__file__), "config.example.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["recipes"], ad.DEFAULT_RECIPES)


class AndroidApp(unittest.TestCase):
    def test_events_for_the_app(self):
        import k4server
        start = k4server.events_since(-1)
        self.assertEqual(start["events"], [])
        with tempfile.TemporaryDirectory() as d:
            png = os.path.join(d, "a.png")
            write(png, b"\x89PNG")
            k4server.add_event("🎉 Terminada", png, camera=True)
            k4server.add_event("sin imagen")
            got = k4server.events_since(start["last"])
        self.assertEqual([e["text"] for e in got["events"]], ["🎉 Terminada", "sin imagen"])
        self.assertEqual([(e["picture"], e["camera"]) for e in got["events"]], [(True, True), (False, False)])
        self.assertNotIn("_picture", got["events"][0])
        self.assertEqual(got["events"][1]["page"], "/")
        self.assertEqual(k4server.events_since(got["last"])["events"], [])

    def test_discovery_answers_on_the_network(self):
        import socket
        import k4server
        cfg = {"web": {"port": 8765}, "public_url": "https://pc.tail.ts.net"}
        try:
            disc = k4server.Discovery(cfg)
        except OSError:
            self.skipTest("UDP port in use (a Kobra 4 Server is running)")
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.settimeout(3)
                s.sendto(b"KOBRA4?", ("127.0.0.1", k4server.DISCOVERY_PORT))
                answer = json.loads(s.recvfrom(1024)[0])
                s.sendto(b"otra cosa", ("127.0.0.1", k4server.DISCOVERY_PORT))
                with self.assertRaises(socket.timeout):
                    s.settimeout(0.5)
                    s.recvfrom(1024)
        finally:
            disc.close()
        self.assertTrue(answer["kobra4"])
        self.assertEqual((answer["port"], answer["remote"], answer["version"]), (8765, "https://pc.tail.ts.net",
                                                                                  k4server.VERSION))

    def test_app_share_upload_and_events_over_http(self):
        import base64
        import http.client
        import threading
        import k4server
        with tempfile.TemporaryDirectory() as d:
            cfg = k4server.normalize_config({"recipes": [{"name": "r"}], "orca_path": os.path.join(d, "orca.exe"),
                                             "web": {"port": 0, "host": "127.0.0.1", "password": "1234"}},
                                            os.path.join(d, "trabajo"))
            jobs = k4server.Jobs(cfg)
            server = k4server.make_server(cfg, jobs)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                port = server.server_address[1]
                auth = {"Authorization": "Basic " + base64.b64encode(b":1234").decode()}

                def call(method, path, body=None, headers=None):
                    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
                    c.request(method, path, body=body, headers={**auth, **(headers or {})})
                    r = c.getresponse()
                    data = r.read()
                    c.close()
                    return r.status, data

                status, data = call("POST", "/api/pending", b"solid cubo\nendsolid", {"X-Filename": "mi+cubo.stl"})
                self.assertEqual(status, 200)
                token = json.loads(data)
                self.assertEqual(token["name"], "mi cubo.stl")
                status, data = call("GET", "/api/pending/" + token["pending"])
                self.assertEqual((status, data), (200, b"solid cubo\nendsolid"))
                k4server.add_event("hola")
                status, data = call("GET", "/api/events?since=0")
                self.assertIn("hola", [e["text"] for e in json.loads(data)["events"]])
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
                c.request("GET", "/api/events?since=0")
                self.assertEqual(c.getresponse().status, 401)  # the password is needed
                c.close()
            finally:
                server.shutdown()
                server.server_close()
                jobs.close()


class BambuProjects(unittest.TestCase):
    def test_invalid_keys_and_project_copy(self):
        import zipfile
        out = ("Param values in 3mf/config error: \nretraction_distances_when_cut: 0 not in range [10, 18]\n"
               "  z_hop: -1 not in range [0, 5]\nother line\n")
        self.assertEqual(slicing.invalid_project_keys(out), {"retraction_distances_when_cut", "z_hop"})
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "pieza.3mf")
            with zipfile.ZipFile(src, "w") as z:
                z.writestr("3D/3dmodel.model", "<model/>")
                z.writestr("Metadata/project_settings.config",
                           json.dumps({"retraction_distances_when_cut": ["0"], "layer_height": "0.2"}))
            copy = slicing.project_without_keys(src, {"retraction_distances_when_cut"}, d)
            self.assertEqual(os.path.basename(copy), "pieza.3mf")
            self.assertNotEqual(copy, src)
            with zipfile.ZipFile(copy) as z:
                self.assertEqual(json.loads(z.read("Metadata/project_settings.config")), {"layer_height": "0.2"})
                self.assertEqual(z.read("3D/3dmodel.model"), b"<model/>")

    def test_plates_merged_into_one(self):
        import re
        import zipfile
        plate = ('  <plate>\n    <metadata key="plater_id" value="{n}"/>\n    <metadata key="locked" value="true"/>\n'
                 '    <model_instance>\n      <metadata key="object_id" value="{n}"/>\n    </model_instance>\n  </plate>\n')
        config = "<config>\n" + "".join(plate.format(n=n) for n in (1, 2, 3)) + "</config>\n"
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "varias.3mf")
            with zipfile.ZipFile(src, "w") as z:
                z.writestr("Metadata/model_settings.config", config)
            copy = slicing.single_plate_project(src, d)
            self.assertNotEqual(copy, src)
            with zipfile.ZipFile(copy) as z:
                merged = z.read("Metadata/model_settings.config").decode()
            self.assertEqual(merged.count("<plate>"), 1)
            self.assertEqual(re.findall(r'object_id" value="(\d)', merged), ["1", "2", "3"])
            self.assertIn('"locked" value="false"', merged)
            stl = os.path.join(d, "a.stl")
            self.assertEqual(slicing.single_plate_project(stl, d), stl)


def write(path, data: bytes):
    with open(path, "wb") as f:
        f.write(data)


class SavedPrints(unittest.TestCase):
    GCODE = ["; filament used [g] = 10.50, 0.00, 4.25\n", "; total filament used [g] = 14.75\n",
             "; filament_type = PLA;PETG;PLA-CF\n"]

    def test_usage_and_cost(self):
        import library
        usage = library.filament_usage(self.GCODE)
        self.assertEqual(usage, [{"type": "PLA", "grams": 10.5}, {"type": "PLA-CF", "grams": 4.25}])
        self.assertIsNone(library.cost(usage, {"PETG": 20}))  # a used material without a price
        self.assertEqual(library.price_for({"PLA": 20}, "PLA-CF"), 20)  # without its own price, the base material's
        self.assertEqual(library.price_for({"PLA": 20}, "PLA Silk"), 20)
        self.assertEqual(library.cost(usage, {"PLA": 20, "PLA-CF": 40}), 0.38)
        self.assertEqual(library.cost(library.filament_usage(["; total filament used [g] = 50\n"]), {"PLA": 18}), 0.9)
        self.assertEqual(library.money(1.5), "1,50 €")

    def test_keeps_newest_and_pinned(self):
        import library
        with tempfile.TemporaryDirectory() as d:
            g = os.path.join(d, "pieza.gcode")
            write(g, b"G1\n")
            lib =library.Library(os.path.join(d, "lib"), keep=2)
            first = lib.add("pieza.stl", g, "", {"printer": "p"}, "PLA", "1h", [{"type": "PLA", "grams": 5}], [])
            lib.pin(first, True)
            ids = [lib.add(f"m{i}.stl", g, "", {}, "", "", [], []) for i in range(3)]
            self.assertEqual(len(set(ids)), 3)  # even when saved within the same millisecond
            kept = [e["id"] for e in lib.entries()]
            self.assertIn(first, kept)
            self.assertEqual(sorted(kept), sorted([first] + ids[1:]))
            self.assertEqual(lib.get(first)["recipe"], {"printer": "p"})
            lib.set_prices({"pla": "19,5", "bad": "x"})
            self.assertEqual(lib.prices(), {"PLA": 19.5})
            self.assertEqual(lib.listing()[-1]["cost"], "0,10 €")
            month = lib.spending([{"t": 1795876394, "usage": [{"type": "PLA", "grams": 100}]},
                                  {"t": 1795876394, "usage": [{"type": "PETG", "grams": 10}]},
                                  {"t": 1795876394, "usage": []}])[0]
            self.assertEqual((month["month"], month["prints"], month["grams"], month["cost"], month["unpriced"]),
                             ("2026-11", 2, 110.0, "1,95 €", 1))
            with self.assertRaises(ValueError):
                lib.get("../x")

    def test_slicing_again_replaces_the_earlier_copy(self):
        import library
        with tempfile.TemporaryDirectory() as d:
            beds = [os.path.join(d, f"Napkin (cama {i} de 2).gcode") for i in (1, 2)]
            for g in beds:
                write(g, b"G1\n")
            lib = library.Library(os.path.join(d, "lib"))
            removed = []
            lib.on_remove = removed.append
            old = [lib.add("Napkin.3mf", g, "", {}, "", "", [], []) for g in beds]
            lib.mark_printed(old[0])
            pinned = lib.add("Napkin.3mf", beds[0], "", {}, "", "", [], [])
            lib.pin(pinned, True)
            new = [lib.add("Napkin.3mf", g, "", {}, "", "", [], []) for g in beds]
            other = lib.add("Otra.stl", beds[0], "", {}, "", "", [], [])
            kept = sorted(e["id"] for e in lib.entries())
            self.assertEqual(kept, sorted([pinned, other] + new))  # one copy per bed, plus the pinned one
            self.assertEqual(sorted(r["id"] for r in removed), sorted(old))  # their cloud copies go too
            self.assertEqual(lib.get(pinned)["printed"], 1)  # the print count carries over to the copy that replaced it

    def test_history_usage(self):
        import library
        finished = {"print_status": 2, "material": "5668", "end_time": 1795880671, "gcode_name": "alargador",
                    "slice_result": '{"filament used [g]":[16.59,0,0,0]}', "slice_param": '{"filament_type":"PLA;PLA;PLA;PLA"}'}
        u = library.project_usage(finished)
        self.assertEqual(u["t"], 1795880671)
        self.assertEqual([x["type"] for x in u["usage"]], ["PLA"])
        self.assertAlmostEqual(u["usage"][0]["grams"], 16.9, delta=0.3)  # 5668 mm of 1.75 mm PLA
        two = dict(finished, material="1000", slice_result='{"filament used [g]":[3,0,1]}',
                   slice_param='{"filament_type":"PLA;PLA;PETG"}')
        grams = {x["type"]: x["grams"] for x in library.project_usage(two)["usage"]}
        self.assertAlmostEqual(grams["PLA"] / grams["PETG"], 3, delta=0.01)
        usb = {"print_status": 2, "material": "793", "slice_result": None, "slice_param": None, "create_time": 5}
        self.assertEqual(library.project_usage(usb)["usage"][0]["type"], "PLA")
        self.assertIsNone(library.project_usage({"print_status": 3, "material": "0", "slice_result": None}))
        self.assertIsNone(library.project_usage({"print_status": 1, "material": 0,
                                                 "slice_result": '{"filament used [g]":[85.38]}'}))

    def test_reprint_is_ready_without_slicing(self):
        import k4server
        with tempfile.TemporaryDirectory() as d:
            cfg = k4server.normalize_config({"recipes": [{"name": "r"}], "orca_path": os.path.join(d, "orca.exe")},
                                            os.path.join(d, "trabajo"))
            jobs = k4server.Jobs(cfg)
            try:
                g = os.path.join(d, "pieza.gcode")
                write(g, b"G1\n")
                entry = jobs.library.add("pieza.stl", g, "", {"printer": "p"}, "PLA", "1h", [], [])
                jobs.printer_status = lambda max_age=0: {"slots": []}
                job = jobs.add_saved(entry)
                self.assertTrue(job["ready"])
                self.assertEqual(job["file"], "pieza")
                self.assertTrue(os.path.isfile(job["_gcode"]))
                self.assertNotEqual(job["_gcode"], jobs.library.gcode_path(jobs.library.get(entry)))
                jobs.act(job["id"], "discard")
                self.assertTrue(os.path.isfile(jobs.library.gcode_path(jobs.library.get(entry))))
            finally:
                jobs.close()

    def test_ntfy_request(self):
        import urllib.parse
        import k4server
        with tempfile.TemporaryDirectory() as d:
            png = os.path.join(d, "a.png")
            write(png, b"\x89PNG")
            cfg = {"ntfy_topic": "tema", "public_url": "https://pc.tail.ts.net"}
            req = k4server.ntfy_request(cfg, "🎉 Terminada", png, camera=True)
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(req.full_url).query)
            self.assertEqual(req.get_method(), "PUT")
            self.assertEqual(req.data, b"\x89PNG")
            self.assertEqual(q["message"], ["🎉 Terminada"])
            self.assertEqual(q["click"], ["https://pc.tail.ts.net/camera"])
            self.assertIn("view, 📷 Ver cámara, https://pc.tail.ts.net/camera", q["actions"][0])
            req = k4server.ntfy_request({"ntfy_topic": "tema", "public_url": "http://192.168.1.5:8765"}, "Hola", "",
                                        camera=True)
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(req.full_url).query)
            self.assertEqual((req.get_method(), req.data), ("POST", "Hola".encode()))
            self.assertNotIn("camera", q["actions"][0])


REPO_PROFILES = os.path.join(os.path.dirname(__file__), "..", "..", "resources", "profiles", "Anycubic")


@unittest.skipUnless(os.path.isdir(os.path.join(REPO_PROFILES, "machine")), "repo profiles not checked out")
def fake_gcode(speed=80, size=20.0, layers=10, seam="aligned", limit=12, e_per_mm=0.033, brim="no_brim",
               absolute=False, seam_y=None, accel=20000, first_speed=40, cool_time=0.5, cfg=(), cmds=()):
    """A square part printed as outer wall loops starting at the back middle, with Orca's settings block."""
    s, out, e = size, [], 0.0
    out.append("M82\n" if absolute else "M83\n")
    out += [f"SET_VELOCITY_LIMIT ACCEL={accel} SQUARE_CORNER_VELOCITY=5 MINIMUM_CRUISE_RATIO=0.5\n", "M106 S0\n"]
    own_fan = any(c.startswith("M106") for c in cmds)  # otherwise, like Orca: off on the first layer, then full
    out += [c + "\n" for c in cmds]
    for n in range(1, layers + 1):
        z = round(n * 0.2, 2)
        out += [";LAYER_CHANGE\n", f";Z:{z}\n"] + (["M106 S255\n"] if n == 2 and not own_fan else [])
        out += ["EXCLUDE_OBJECT_START NAME=pieza\n", ";TYPE:Outer wall\n",
                f"G1 X{s / 2} Y{s if seam_y is None else seam_y} Z{z} F12000\n",
                f"G1 F{(min(speed, first_speed) if n == 1 else speed) * 60}\n"]
        px, py = s / 2, s if seam_y is None else seam_y
        for x, y in ((s, s), (s, 0), (0, 0), (0, s), (s / 2, s)):
            de = e_per_mm * ((x - px) ** 2 + (y - py) ** 2) ** 0.5
            e += de
            px, py = x, y
            out.append(f"G1 X{x} Y{y} E{e if absolute else de:.5f}\n")
        out.append("EXCLUDE_OBJECT_END NAME=pieza\n")
    out += [f"; outer_wall_speed = {speed}\n", f"; seam_position = {seam}\n", "; filament_diameter = 1.75\n",
            f"; filament_max_volumetric_speed = {limit}\n", "; filament_type = PLA\n", "; layer_height = 0.2\n",
            "; outer_wall_line_width = 0.42\n", f"; brim_type = {brim}\n", "; brim_width = 5\n",
            f"; slow_down_layer_time = {cool_time}\n"] + [f"; {c}\n" for c in cfg]
    return out


class GcodeReview(unittest.TestCase):
    def by_title(self, lines, word):
        import gcode_check
        return next(c for c in gcode_check.review(lines) if word in c["title"])

    def test_vfa_band_warns_and_suggests_a_speed_outside(self):
        c = self.by_title(fake_gcode(speed=60), "VFA")
        self.assertEqual((c["level"], c["fix"]), ("warn", {"outer_wall_speed": "70"}))  # the closest clean speed
        self.assertEqual(c["chart"]["kind"], "speed")
        c = self.by_title(fake_gcode(speed=100, limit=8), "VFA")
        self.assertIn("90–110", c["detail"])
        self.assertEqual(c["fix"], {"outer_wall_speed": "85"})  # 120 mm/s would go over the filament's flow
        self.assertEqual(self.by_title(fake_gcode(speed=80), "Velocidad")["level"], "ok")

    def test_vfa_uses_the_real_speed(self):
        # F is 80 mm/s, but with 300 mm/s² the 20 mm sides only reach about 55 mm/s
        c = self.by_title(fake_gcode(speed=80, accel=300), "VFA")
        self.assertEqual(c["level"], "warn")
        self.assertIn("45–65", c["detail"])

    def test_own_bands(self):
        import gcode_check
        self.assertEqual(gcode_check.parse_bands("45-65, 90–110"), [[45.0, 65.0], [90.0, 110.0]])
        self.assertEqual(gcode_check.parse_bands("  "), [])
        for wrong in ("65-45", "abc", "50"):
            with self.assertRaises(ValueError):
                gcode_check.parse_bands(wrong)
        checks = gcode_check.review(fake_gcode(speed=80), bands=[[70, 90]])
        self.assertEqual(next(c for c in checks if "VFA" in c["title"])["level"], "warn")
        checks = gcode_check.review(fake_gcode(speed=60), bands=[])
        self.assertEqual(next(c for c in checks if "perímetro" in c["title"])["level"], "ok")
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "revision.json")
            self.assertEqual(gcode_check.load_settings(path)["vfa_bands"], gcode_check.DEFAULT_BANDS)
            gcode_check.save_settings(path, {"vfa_bands": "50-70"})
            self.assertEqual(gcode_check.load_settings(path), {"vfa_bands": [[50.0, 70.0]], "materials": {}})

    def test_motion_planner(self):
        import math
        import motion
        m = motion.Moves()
        m.add(100, 0, 100, 1000, 5, 0)  # 100 mm at 100 mm/s, 1000 mm/s²: 0.1 s up, 90 mm cruise, 0.1 s down
        start, peak, end = motion.plan(m)
        self.assertEqual((start[0], peak[0], end[0]), (0.0, 10000.0, 0.0))
        self.assertAlmostEqual(motion.move_time(100, start[0], peak[0], end[0], 1000), 1.1)
        self.assertAlmostEqual(motion.length_in_band(100, 0, 10000, 0, 1000, 40, 60), 2 * (3600 - 1600) / 2000)
        m.add(0, 100, 100, 1000, 5, 0)  # a square corner: Klipper passes it at square_corner_velocity
        start, peak, end = motion.plan(m)
        self.assertAlmostEqual(math.sqrt(end[0]), 5.0, places=6)
        self.assertAlmostEqual(start[1], end[0])
        m = motion.Moves()
        m.add(2, 0, 100, 1000, 5, 0.5)  # too short to reach 100: a triangle, half of it at the peak
        start, peak, end = motion.plan(m)
        self.assertAlmostEqual(peak[0], 1000.0)
        self.assertAlmostEqual(motion.length_in_bands(m, [0], (start, peak, end), [[0, 1000]]), 2.0)

    def test_flow_per_layer_chart(self):
        import gcode_check
        flow = next(c for c in gcode_check.review(fake_gcode(speed=150, layers=30)) if "Caudal" in c["title"])
        chart = flow["chart"]
        self.assertEqual((chart["kind"], chart["limit"], len(chart["points"])), ("flow", 12.0, 30))
        self.assertAlmostEqual(chart["points"][-1][0], 6.0)
        self.assertIn("Va al límite entre", flow["detail"])

    def test_flow_over_the_filament_limit(self):
        c = self.by_title(fake_gcode(speed=200), "Caudal")  # 0.033 mm × 2.405 mm² × 200 mm/s = 15.9 mm³/s
        self.assertEqual(c["level"], "warn")
        self.assertIn("15,9", c["detail"])
        self.assertEqual(c["fix"], {"outer_wall_speed": "143"})
        self.assertEqual(self.by_title(fake_gcode(speed=80), "Caudal")["level"], "ok")
        self.assertEqual(self.by_title(fake_gcode(speed=140), "Caudal")["level"], "info")  # 11.1 of 12
        same = self.by_title(fake_gcode(speed=200, absolute=True), "Caudal")
        self.assertEqual(same["detail"], c["detail"])

    def test_tall_narrow_part_may_tip_over(self):
        c = self.by_title(fake_gcode(size=5, layers=100), "vuelco")  # 20 mm on 5 mm: 4:1
        self.assertEqual(c["level"], "warn")
        self.assertEqual(c["fix"], {"brim_type": "outer_only", "brim_width": "8"})
        c = self.by_title(fake_gcode(size=5, layers=100, brim="outer_only"), "vuelco")
        self.assertEqual((c["level"], c["fix"]), ("info", {"brim_width": "10"}))
        self.assertEqual(self.by_title(fake_gcode(size=20, layers=10), "Estable")["level"], "ok")

    def test_seam(self):
        c = self.by_title(fake_gcode(seam="random"), "Costura")
        self.assertEqual((c["level"], c["fix"]), ("warn", {"seam_position": "aligned_back"}))
        c = self.by_title(fake_gcode(), "Costura")
        self.assertEqual(c["level"], "ok")
        self.assertIn("detrás", c["detail"])
        self.assertEqual(self.by_title(fake_gcode(seam_y=0), "Costura")["level"], "info")  # in front

    def test_cooling(self):
        c = self.by_title(fake_gcode(cool_time=8, cfg=["slow_down_for_layer_cooling = 0"]), "enfriar")
        self.assertEqual((c["level"], c["fix"]), ("warn", {"slow_down_for_layer_cooling": "1"}))
        c = self.by_title(fake_gcode(cool_time=8, cfg=["slow_down_min_speed = 20"]), "enfriar")
        self.assertEqual(c["fix"], {"slow_down_min_speed": "10"})
        import gcode_check
        full = {"fan_min_speed": ["100"], "fan_max_speed": ["100"]}  # the Kobra 4 PLA profile
        c = next(c for c in gcode_check.review(fake_gcode(cmds=["M106 S51"]), profile=full) if "ventilador" in c["title"])
        self.assertEqual(c["fix"], {"fan_min_speed": "100", "fan_max_speed": "100"})  # 20 %: a 3MF changed it
        c = self.by_title(fake_gcode(cmds=["M106 S51"], cfg=["fan_min_speed = 100", "fan_max_speed = 100"]),
                          "ventilador")
        self.assertEqual((c["level"], c["fix"]), ("warn", None))  # the G-code itself does not follow its settings
        abs_profile = {"fan_min_speed": ["10"], "fan_max_speed": ["30"]}
        c = next(c for c in gcode_check.review(fake_gcode(cmds=["M106 S255"], cfg=["filament_type = ABS"]),
                                               profile=abs_profile) if "ventilador" in c["title"])
        self.assertEqual(c["fix"], {"fan_min_speed": "10", "fan_max_speed": "30"})
        checks = gcode_check.review(fake_gcode(cmds=["M106 S255"]), profile=full)
        self.assertEqual(next(c for c in checks if c["title"] == "Enfriamiento")["level"], "ok")
        first = next(c for c in gcode_check.review(fake_gcode(cmds=["M106 S255"]),
                                                   profile={**full, "close_fan_the_first_x_layers": ["1"]})
                     if "primera capa" in c["title"])
        self.assertEqual(first["fix"], {"close_fan_the_first_x_layers": "1"})
        self.assertEqual(self.by_title(fake_gcode(cmds=["M106 P2 S0", "M106 S255"]), "Enfriamiento")["level"], "ok")

    def test_first_layer(self):
        import gcode_check
        c = self.by_title(fake_gcode(first_speed=90), "Primera capa rápida")  # walls: 60 mm/s for PLA
        self.assertEqual(c["fix"], {"initial_layer_speed": "50"})
        plate = ["curr_bed_type = Textured PEI Plate", "textured_plate_temp_initial_layer = 60"]
        c = self.by_title(fake_gcode(cmds=["M140 S40"], cfg=plate), "cama")  # the G-code does not follow the profile
        self.assertEqual(c["fix"], {"textured_plate_temp_initial_layer": "60"})
        checks = gcode_check.review(fake_gcode(cmds=["M140 S62"], cfg=plate))  # the profile's own value: respected
        self.assertFalse(any(c["title"] == "Temperatura de la cama" for c in checks))
        c = self.by_title(fake_gcode(cfg=["initial_layer_print_height = 0.1", "nozzle_diameter = 0.4"]), "Altura")
        self.assertEqual(c["fix"], {"initial_layer_print_height": "0.2"})
        c = self.by_title(fake_gcode(cfg=["initial_layer_line_width = 90%"]), "estrecha")
        self.assertEqual(c["fix"], {"initial_layer_line_width": "0.5"})
        ok = self.by_title(fake_gcode(cmds=["G9111 bedTemp=60 extruderTemp=220"]), "Primera capa")
        self.assertEqual(ok["level"], "ok")
        self.assertIn("cama a 60 °C", ok["detail"])

    def test_temperature(self):
        rng = ["nozzle_temperature_range_low = 190", "nozzle_temperature_range_high = 230"]
        c = self.by_title(fake_gcode(cmds=["M104 S250"], cfg=rng), "rango")
        self.assertEqual(c["fix"], {"nozzle_temperature": "210", "nozzle_temperature_initial_layer": "210"})
        c = self.by_title(fake_gcode(speed=150, cmds=["M104 S195"], cfg=rng), "caudal")  # about 11 mm³/s of PLA
        self.assertEqual(c["level"], "warn")
        self.assertEqual(c["fix"], {"nozzle_temperature": "220"})
        self.assertEqual(self.by_title(fake_gcode(cmds=["M104 S220"], cfg=rng), "Temperatura")["level"], "ok")

    def test_manufacturer_ranges_win(self):
        import gcode_check
        rng = ["nozzle_temperature_range_low = 190", "nozzle_temperature_range_high = 230"]
        lines = fake_gcode(cmds=["M104 S225", "M140 S55"], cfg=rng + ["textured_plate_temp_initial_layer = 55"])
        checks = gcode_check.review(lines)  # 225 °C is in the profile's range; 55 °C is the profile's bed
        self.assertFalse(any("rango" in c["title"] for c in checks))
        self.assertFalse(any(c["title"] == "Temperatura de la cama" for c in checks))
        mine = {"pla": {"nozzle": ["190", "215"], "bed": ["60", "75"]}}  # what this spool's label says
        checks = gcode_check.review(lines, materials=mine)
        c = next(c for c in checks if "rango" in c["title"])
        self.assertIn("el fabricante dice de 190 a 215", c["detail"])
        self.assertEqual(c["fix"], {"nozzle_temperature": "205", "nozzle_temperature_initial_layer": "205"})
        self.assertTrue(any(c["title"] == "Temperatura de la cama" for c in checks))  # the label says 60-75
        self.assertEqual(gcode_check.parse_materials({"PETG": {"nozzle": ["", ""], "bed": [70, 80]}, "X": {}}),
                         {"PETG": {"bed": [70.0, 80.0]}})
        for wrong in ({"PLA": {"nozzle": [230, 190]}}, {"PLA": {"bed": [60, ""]}}, {"PLA": {"nozzle": [50, 60]}}):
            with self.assertRaises(ValueError):
                gcode_check.parse_materials(wrong)
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "revision.json")
            gcode_check.save_settings(path, {"vfa_bands": "50-70"})
            gcode_check.save_settings(path, {"materials": mine})  # keeps the bands
            self.assertEqual(gcode_check.load_settings(path),
                             {"vfa_bands": [[50.0, 70.0]], "materials": {"PLA": {"nozzle": [190.0, 215.0],
                                                                                 "bed": [60.0, 75.0]}}})

    def test_strings_and_top(self):
        import gcode_check
        profile = {"filament_retraction_length": ["nil"], "retraction_length": ["0.8"]}  # the printer's 0.8 mm
        c = next(c for c in gcode_check.review(fake_gcode(cfg=["retraction_length = 3"]), profile=profile)
                 if "retracción" in c["title"])
        self.assertEqual(c["fix"], {"filament_retraction_length": "0.8"})
        self.assertEqual(self.by_title(fake_gcode(cfg=["retraction_length = 3"]), "Hilos")["level"], "ok")  # no profile
        c = self.by_title(fake_gcode(cfg=["retraction_length = 3", "filament_retraction_length = 1"]), "Hilos")
        self.assertEqual(c["level"], "ok")  # the filament's own value wins
        c = self.by_title(fake_gcode(cfg=["top_shell_layers = 2", "sparse_infill_density = 10%"]), "Techo")
        self.assertEqual(c["fix"], {"top_shell_layers": "5"})
        retracts = ["M83", "G1 E-0.4", "G1 X1 Y1 E-0.2", "G1 X2 Y2 E-0.2", "G1 E0.8"]  # a wipe: one retraction
        import gcode_check
        self.assertEqual(sum(gcode_check.scan(retracts)["retracts"].values()), 1)
        self.assertIn("filament_retraction_length", slicing.settings_schema()["options"])

    def test_min_width_and_fixes(self):
        import gcode_check
        import math
        a = math.radians(30)
        rect = [(x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a))
                for x, y in ((0, 0), (10, 0), (10, 4), (0, 4))]
        self.assertAlmostEqual(gcode_check.min_width(rect), 4.0, places=6)
        self.assertEqual(gcode_check.review(["; nothing\n"]), [])
        checks = gcode_check.review(fake_gcode(speed=60, seam="random"))
        self.assertEqual(gcode_check.fixes(checks), {"outer_wall_speed": "70", "seam_position": "aligned_back"})

    def test_fix_reslices_with_the_suggested_settings(self):
        import k4server
        with tempfile.TemporaryDirectory() as d:
            cfg = k4server.normalize_config({"recipes": [{"name": "r"}], "orca_path": os.path.join(d, "orca.exe")},
                                            os.path.join(d, "trabajo"))
            jobs = k4server.Jobs(cfg)
            try:
                model, g = os.path.join(d, "pieza.stl"), os.path.join(d, "pieza.gcode")
                write(model, b"solid")
                write(g, "".join(fake_gcode(speed=60)).encode())
                job = {"id": "1.000", "file": "pieza.stl", "recipe": "PLA", "action": "preview", "state": "Listo",
                       "detail": "", "time": "", "ready": True, "_recipe": {"overrides": {"top_shell_layers": "5"}},
                       "_model": model, "_gcode": g, "_named": True}
                jobs.history.insert(0, job)
                jobs.review_gcode(job)
                self.assertTrue(job["can_fix"])
                self.assertIn("checks", k4server.escape_job(job))
                jobs.queue.put = lambda item: None  # no slicing here
                with self.assertRaises(ValueError):
                    jobs.act("1.000", "fix", pick=[])  # every fix unticked on the phone
                self.assertTrue(job["ready"])
                job["_est"] = {"seconds": 3000, "grams": 20.0, "price": 0.30}
                jobs.act("1.000", "fix", pick=[i for i, c in enumerate(job["checks"]) if c.get("fix")])
                self.assertEqual(job["_before"]["seconds"], 3000)  # to say what the fixes cost
                self.assertEqual(job["_recipe"]["overrides"], {"top_shell_layers": "5", "outer_wall_speed": "70"})
                self.assertEqual((job["state"], job["ready"], job["checks"]), ("En cola", False, []))
                ch = job["changes"]["outer_wall_speed"]  # the card says what changed, from what
                self.assertEqual((ch["old"], ch["new"]), ("60", "70"))
                self.assertIn("changes", k4server.escape_job(job))
                with self.assertRaises(ValueError):
                    jobs.act("1.000", "fix")  # no longer waiting
                job["ready"] = True
                with self.assertRaises(ValueError):
                    jobs.act("1.000", "retune", values={"outer_wall_speed": "0"})  # out of range
                job["ready"] = True
                with self.assertRaises(ValueError):
                    jobs.act("1.000", "retune", values={"outer_wall_speed": "rápido"})  # not a number
                job["ready"] = True
                jobs.act("1.000", "retune", values={"outer_wall_speed": "85", "brim_width": "9"})  # own value
                self.assertEqual(job["_recipe"]["overrides"], {"top_shell_layers": "5", "outer_wall_speed": "85"})
                job["ready"] = True
                with self.assertRaises(ValueError):
                    jobs.act("1.000", "keep")  # not from a shortcut of the phone: it needs a name
                job["ready"] = True
                jobs.act("1.000", "keep", name="Pieza fina")  # use it always: a new shortcut
                kept = k4server.load_user_recipes(cfg)[0]
                self.assertEqual((kept["name"], job["kept"]), ("Pieza fina", "Pieza fina"))
                self.assertEqual(kept["options"]["overrides"]["outer_wall_speed"], "85")
                self.assertEqual(k4server.find_recipe(cfg, "Pieza fina")["overrides"]["outer_wall_speed"], "85")
                job["ready"] = True
                jobs.act("1.000", "retune", values={"outer_wall_speed": None})  # back to the original
                self.assertEqual(job["_recipe"]["overrides"], {"top_shell_layers": "5"})
                self.assertEqual(job["changes"]["outer_wall_speed"]["new"], "60")
            finally:
                jobs.close()


    def test_compare_estimates(self):
        import k4server
        self.assertEqual(k4server.duration_seconds("1h 50m 54s"), 6654)
        self.assertEqual(k4server.compare_estimates({"seconds": 2653, "grams": 21.53, "price": 0.32},
                                                    {"seconds": 2900, "grams": 22.7, "price": 0.34}),
                         "+4 min · +1,2 g · +0,02 €")
        self.assertEqual(k4server.compare_estimates({"seconds": 100, "grams": 5.0, "price": None},
                                                    {"seconds": 70, "grams": 4.5, "price": None}), "−30 s · −0,5 g")

    def test_saving_bands_reviews_waiting_jobs_again(self):
        import k4server
        import time
        with tempfile.TemporaryDirectory() as d:
            cfg = k4server.normalize_config({"recipes": [{"name": "r"}], "orca_path": os.path.join(d, "orca.exe")},
                                            os.path.join(d, "trabajo"))
            jobs = k4server.Jobs(cfg)
            try:
                g = os.path.join(d, "pieza.gcode")
                write(g, "".join(fake_gcode(speed=60)).encode())
                job = {"id": "2.000", "file": "pieza", "recipe": "", "action": "preview", "state": "Listo",
                       "detail": "", "time": "", "ready": True, "_recipe": {}, "_model": "", "_gcode": g}
                jobs.history.insert(0, job)
                jobs.review_gcode(job)
                self.assertTrue(any("VFA" in c["title"] for c in job["checks"]))
                self.assertFalse(job["can_fix"])  # no model to slice again
                with self.assertRaises(ValueError):
                    jobs.set_review_settings({"vfa_bands": "70-50"})
                self.assertEqual(jobs.set_review_settings({"vfa_bands": "100-120"})["vfa_bands"], [[100.0, 120.0]])
                for _ in range(100):
                    if not any("VFA" in c["title"] for c in job["checks"]):
                        break
                    time.sleep(0.05)
                self.assertFalse(any("VFA" in c["title"] for c in job["checks"]))
                self.assertTrue(os.path.isfile(cfg["review_path"]))
            finally:
                jobs.close()


    def test_print_now_stops_when_the_review_warns(self):
        import k4server
        with tempfile.TemporaryDirectory() as d:
            cfg = k4server.normalize_config({"recipes": [{"name": "r"}], "orca_path": os.path.join(d, "orca.exe")},
                                            os.path.join(d, "trabajo"))
            jobs = k4server.Jobs(cfg)
            try:
                sent = []
                jobs.send = sent.append
                jobs.make_preview = lambda *a: None
                for n, speed in enumerate((60, 80)):
                    g = os.path.join(d, f"pieza{n}.gcode")
                    write(g, "".join(fake_gcode(speed=speed)).encode())
                    job = {"id": f"3.00{n}", "file": "pieza", "recipe": "", "action": "print", "state": "",
                           "detail": "", "time": "", "ready": False, "_recipe": {}, "_model": "", "_gcode": ""}
                    jobs.finish_slice(job, g)
                    if speed == 60:  # outer wall in a VFA band: waits on the phone
                        self.assertEqual((job["action"], job["ready"], sent), ("preview", True, []))
                        self.assertIn("no se ha impreso", job["detail"])
                    else:
                        self.assertEqual((job["action"], sent), ("print", [job]))
            finally:
                jobs.close()


class RepoProfiles(unittest.TestCase):
    def test_catalog_and_filament_for_slot(self):
        c = slicing.kobra4_catalog(REPO_PROFILES)
        self.assertEqual([p["nozzle"] for p in c["printers"]], ["0.25", "0.4", "0.6", "0.8"])
        p = "Anycubic Kobra 4 0.4 nozzle"
        self.assertIn("0.20mm Standard @" + p, c["process"][p])
        self.assertEqual(slicing.pick_filament(c, p, "PETG"), "Anycubic PETG @" + p)
        self.assertEqual(slicing.pick_filament(c, p, "PLA Silk"), "Anycubic PLA Silk @" + p)
        with self.assertRaises(slicing.SliceError):
            slicing.pick_filament(c, p, "NYLON")

    def test_example_recipes_resolve(self):
        index = slicing.index_presets(REPO_PROFILES)
        with open(os.path.join(os.path.dirname(__file__), "config.example.json"), encoding="utf-8") as f:
            recipes = json.load(f)["recipes"]
        for r in recipes:
            machine = slicing.flatten_preset(r["printer"], index)
            self.assertEqual(machine["printer_model"], "Anycubic Kobra 4")
            self.assertEqual(str(machine["single_extruder_multi_material"]), "1")
            slicing.flatten_preset(r["process"], index)
            self.assertIn("filament_type", slicing.flatten_preset(r["filament"], index))

    def test_review_compares_with_the_kobra4_profile(self):
        import k4server
        with tempfile.TemporaryDirectory() as d:
            cfg = k4server.normalize_config({"recipes": [{"name": "r"}], "orca_path": os.path.join(d, "orca.exe"),
                                             "profiles_dir": REPO_PROFILES}, os.path.join(d, "trabajo"))
            jobs = k4server.Jobs(cfg)
            try:
                p = "Anycubic Kobra 4 0.4 nozzle"
                ref = jobs.profile_reference({"printer": p, "filament": "Anycubic PLA @" + p,
                                              "overrides": {"fan_max_speed": "80"}})
                self.assertEqual(ref["fan_max_speed"], "80")  # the phone's change wins
                for key in ("fan_min_speed", "retraction_length", "nozzle_temperature_range_low",
                            "textured_plate_temp_initial_layer"):
                    self.assertIn(key, ref)
                self.assertEqual(jobs.profile_reference({"printer": "missing"}), {})
            finally:
                jobs.close()


def box(x0, y0, z0, x1, y1, z1) -> list:
    """The 12 triangles of a box, outward facing (counter-clockwise seen from outside)."""
    v = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    faces = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4), (1, 2, 6), (1, 6, 5), (2, 3, 7),
             (2, 7, 6), (3, 0, 4), (3, 4, 7)]
    return [v[a] + v[b] + v[c] for a, b, c in faces]


def binary_stl(path, tris):
    import struct
    with open(path, "wb") as f:
        f.write(b"\0" * 80 + struct.pack("<I", len(tris)))
        for t in tris:
            f.write(struct.pack("<12fH", 0, 0, 0, *t, 0))


class RenamedJob(unittest.TestCase):
    def test_a_name_the_cloud_numbered_keeps_its_slot(self):
        import spools
        maps = {"cesta 70x70": {"t": 1000, "map": {"0": 3}}}
        for name, created, want in (("cesta 70x70(1).gcode", 1005, {"0": 3}), ("cesta 70x70", 99999, {"0": 3}),
                                    ("cesta 70x70(1)", 99999, {}), ("otra(1)", 1005, {})):
            self.assertEqual(spools.mapping_of(maps, {"gcode_name": name, "create_time": created}), want, name)


class CameraPhoto(unittest.TestCase):
    def test_camera_page_has_zoom(self):
        import k4server
        page = k4server.CAMERA_PAGE
        for part in ("zoomBy(1.5)", "zoomTo(1)", "'pointermove'", "touch-action:none"):
            self.assertIn(part, page)

    def test_album_opens_full_screen_with_the_same_zoom(self):
        import k4server
        for part in ('id="albbig"', "albOpen()", "albZoom.by(1.5)", "addEventListener('popstate',albClose)"):
            self.assertIn(part, k4server.PAGE)
        for page in (k4server.PAGE, k4server.CAMERA_PAGE):
            self.assertEqual(page.count("function makeZoom("), 1)
            self.assertNotIn("__ZOOM_JS__", page)

    def test_one_time_token_and_frame(self):
        import base64
        import k4server
        with tempfile.TemporaryDirectory() as d:
            cfg = k4server.normalize_config({"recipes": [{"name": "r"}], "orca_path": os.path.join(d, "o.exe")}, d)
            jobs = k4server.Jobs(cfg)
            try:
                self.assertFalse(jobs.snap_ok("x", "127.0.0.1"))  # no photo being taken
                jobs._snap_token = "abc"
                self.assertTrue(jobs.snap_ok("abc", "127.0.0.1"))
                self.assertFalse(jobs.snap_ok("abc", "192.168.0.10"))  # only the PC's own Edge
                self.assertFalse(jobs.snap_ok("abd", "127.0.0.1"))
                with self.assertRaises(ValueError):
                    jobs.save_frame(b"data:image/png;base64," + base64.b64encode(b"\x89PNG"))
                self.assertEqual(jobs.photo(), 0)
                jobs.save_frame(b"data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xff\xe0 foto"))
                self.assertGreater(jobs.photo(), 0)
                self.assertEqual(open(jobs.photo_path(), "rb").read()[:2], b"\xff\xd8")
            finally:
                jobs.close()


class Overhangs(unittest.TestCase):
    def test_needs_supports(self):
        import overhangs
        with tempfile.TemporaryDirectory() as d:
            cube, tee = os.path.join(d, "cubo.stl"), os.path.join(d, "t.stl")
            binary_stl(cube, box(0, 0, 0, 20, 20, 20))
            # a T: a 4 mm stem and a 40 × 40 mm top plate 20 mm up
            binary_stl(tee, box(18, 18, 0, 22, 22, 20) + box(0, 0, 20, 40, 40, 24))
            self.assertEqual(overhangs.check(cube, {"enable_support": "0"})[0]["level"], "ok")
            found = overhangs.check(tee, {"enable_support": "0", "support_threshold_angle": "30"})[0]
            self.assertEqual(found["level"], "warn")
            self.assertEqual(found["fix"], {"enable_support": "1", "support_type": "tree(auto)"})
            self.assertIn("a 20 mm de la cama", found["detail"])
            self.assertEqual(overhangs.check(tee, {"enable_support": "1", "support_type": "tree(auto)"})[0]["level"], "ok")
            self.assertEqual(overhangs.check(os.path.join(d, "x.step"), {}), [])
            text = os.path.join(d, "t_texto.stl")  # the same T as a text STL
            with open(text, "w") as f:
                f.write("solid t\n" + "".join("facet normal 0 0 0\nouter loop\n" + "".join(
                    f"vertex {t[i]} {t[i + 1]} {t[i + 2]}\n" for i in (0, 3, 6)) + "endloop\nendfacet\n"
                    for t in box(18, 18, 0, 22, 22, 20) + box(0, 0, 20, 40, 40, 24)) + "endsolid t\n")
            self.assertEqual(overhangs.check(text, {})[0]["level"], "warn")

    def test_3mf_items_rest_on_the_bed_each(self):
        import overhangs
        import zipfile
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "dos.3mf")
            # the same cube twice, one item lifted 30 mm by its transform: each object is dropped onto the bed
            verts = [(0, 0, 0), (10, 0, 0), (10, 10, 0), (0, 10, 0), (0, 0, 10), (10, 0, 10), (10, 10, 10), (0, 10, 10)]
            faces = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4), (1, 2, 6), (1, 6, 5), (2, 3, 7),
                     (2, 7, 6), (3, 0, 4), (3, 4, 7)]
            mesh = "<mesh><vertices>" + "".join(f'<vertex x="{x}" y="{y}" z="{z}"/>' for x, y, z in verts) + \
                   "</vertices><triangles>" + "".join(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in faces) + \
                   "</triangles></mesh>"
            model = ('<model xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02"><resources>'
                     f'<object id="1" type="model">{mesh}</object></resources><build><item objectid="1"/>'
                     '<item objectid="1" transform="1 0 0 0 1 0 0 0 1 20 0 30"/></build></model>')
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("3D/3dmodel.model", model)
            parts = overhangs.load(path)
            self.assertEqual([len(p) for p in parts], [12, 12])
            self.assertEqual(min(t[2] for t in parts[1]), 30)
            self.assertEqual(overhangs.check(path, {})[0]["level"], "ok")


class JobStateTest(unittest.TestCase):
    def test_an_unknown_status_is_a_print_being_prepared(self):
        import k4server
        job = {"id": 9, "printer_id": 42, "gcode_name": "a.gcode", "print_status": 7}
        states = {status: ac.job_state(ac.latest_job([dict(job, print_status=status)], "42")) for status in (1, 2, 3, 6, 7)}
        self.assertEqual(states, {1: "imprimiendo", 2: "", 3: "", 6: "precalentando", 7: "preparando"})
        printer = unittest.mock.MagicMock(id="42", online=True, busy=True)
        printer.name = "K4"
        with tempfile.TemporaryDirectory() as d:
            jobs = k4server.Jobs(k4server.normalize_config({"recipes": [{"name": "r"}], "orca_path": os.path.join(d, "o.exe")},
                                                           os.path.join(d, "trabajo")))
            try:
                jobs.cloud = unittest.mock.MagicMock()
                jobs.cloud.printer_info.return_value = {}
                jobs.cloud.list_projects.return_value = [job]
                with unittest.mock.patch.object(k4server, "resolve_printer", lambda cloud, cfg: printer):
                    self.assertEqual(jobs.printer_status(max_age=0)["job"]["state"], "preparando")
                    jobs.cloud.list_projects.return_value = [dict(job, print_status=2)]
                    self.assertIsNone(jobs.printer_status(max_age=0)["job"])
            finally:
                jobs.close()


class SpoolsTest(unittest.TestCase):
    def project(self, pid, grams, name="pieza.gcode", status=2, types="PLA;PETG", colours=None):
        return {"id": pid, "print_status": status, "end_time": int(time.time()) + 5, "gcode_name": name,
                "slice_result": json.dumps({"filament used [g]": grams}),
                "slice_param": json.dumps({"filament_type": types, "extruder_colour": colours or []})}

    def test_set_account_and_shortage(self):
        import spools
        with tempfile.TemporaryDirectory() as d:
            s = spools.Spools(os.path.join(d, "bobinas.json"))
            self.assertEqual(s.set(1, 1000), {"1": 1000})
            s.set(2, "250,5")
            s.remember("pieza.gcode", [{"paint_index": 0, "ams_index": 1}, {"paint_index": 1, "ams_index": 0}])
            # finished job: 30 g of filament 0 (→ slot 2) and 10 g of filament 1 (→ slot 1)
            self.assertTrue(s.account([self.project(7, [30, 10])]))
            left = s.remaining()
            self.assertEqual(left["2"], 220)
            self.assertEqual(left["1"], 990)
            self.assertFalse(s.account([self.project(7, [30, 10])]))  # counted once
            self.assertFalse(s.account([self.project(8, [30], status=1)]))  # still printing
            # an unknown status (levelling and calibrating, before preheating) is not the end of the job
            self.assertFalse(s.account([self.project(8, [30], status=7)]))
            self.assertTrue(s.account([self.project(8, [30])]))
            self.assertEqual(s.remaining()["2"], 190)
            # a print from elsewhere: same material, closest colour
            slots = [{"slot": 1, "loaded": True, "type": "PLA", "color": "#FF0000"},
                     {"slot": 2, "loaded": True, "type": "PLA", "color": "#0000FF"}]
            s.account([self.project(9, [20], name="otra.gcode", types="PLA", colours=[[0, 0, 250]])], lambda: slots)
            self.assertEqual(s.remaining()["2"], 170)
            self.assertEqual(s.shortage([500, 1], [{"paint_index": 0, "ams_index": 1}]),
                             (["la ranura 2 necesita ~500 g y le quedan ~170 g"], []))
            self.assertEqual(s.shortage([5], [{"paint_index": 0, "ams_index": 0}]), ([], []))
            # a spare of the same colour on the shelf: a note, not a problem; too small: still a problem
            spare = lambda slot: [("la bobina Negra de la estantería", 400)]
            problems, notes = s.shortage([500], [{"paint_index": 0, "ams_index": 1}], spare=spare)
            self.assertEqual(problems, [])
            self.assertIn("ten a mano la bobina Negra de la estantería (~400 g)", notes[0])
            problems, _ = s.shortage([900], [{"paint_index": 0, "ams_index": 1}], spare=spare)
            self.assertIn("ni con", problems[0])
            s.set(2, 0)
            self.assertNotIn("2", s.remaining())
            with self.assertRaises(ValueError):
                s.set(1, "mucho")

    def ended(self, pid, when, grams=100):
        return dict(self.project(pid, [grams], types="PLA"), end_time=int(when))

    def linked(self, d, now):
        """Spools whose prints use slot 4, with Spoolman in use for a day and nothing linked."""
        import spools
        s = spools.Spools(os.path.join(d, "bobinas.json"))
        with unittest.mock.patch("time.time", lambda: now - 86400):
            s.account([], spoolman=True)
        s.remember("pieza.gcode", [{"paint_index": 0, "ams_index": 3}])
        return s

    def test_grams_of_a_slot_without_spool_wait_for_one(self):
        now = time.time()
        black = [{"slot": 4, "loaded": True, "type": "PLA", "color": "#212721"}]
        view = {"id": 4, "material": "PLA", "color": "#212721", "left": 1000}
        with tempfile.TemporaryDirectory() as d:
            s = self.linked(d, now)
            self.assertTrue(s.account([self.ended(1, now - 60), self.ended(2, now - 2 * 86400)], lambda: black, True))
            waiting = s.waiting()  # job 2 ended before Spoolman was in use: it waits for nothing
            self.assertEqual([(w["slot"], w["grams"], w["name"], w["color"]) for w in waiting], [(4, 100.0, "pieza", "#212721")])
            self.assertEqual(len(s.news()), 1)
            self.assertEqual(s.news(), [])  # told once
            self.assertFalse(s.account([self.ended(1, now - 60)], lambda: black, True))
            self.assertEqual(s.settle(4, 9, dict(view, id=9, color="#FF0000")), [])  # another colour was loaded since
            self.assertEqual(s.settle(3, 4, view), [])
            self.assertEqual(len(s.settle(4, 4, view)), 1)
            self.assertEqual([(p["spool"], p["grams"]) for p in s.pending()], [(4, 100.0)])
            self.assertEqual(s.waiting(), [])
            # weighed after the print: what the user typed already leaves those grams out
            s.account([self.ended(3, now - 60)], lambda: black, True)
            self.assertEqual(s.settle(4, 4, view, weighed=now), [])
            self.assertEqual((s.waiting(), len(s.pending())), ([], 1))
            # an unknown slot is told, but there is nothing to link
            s.account([dict(self.ended(5, now - 60), gcode_name="otra.gcode")], lambda: [], True)
            self.assertEqual((s.waiting(), [w["slot"] for w in s.news()], s.news()), ([], [0], []))
        with tempfile.TemporaryDirectory() as d:  # without Spoolman nothing waits
            import spools
            s = spools.Spools(os.path.join(d, "bobinas.json"))
            s.set(1, 1000)
            s.remember("pieza.gcode", [{"paint_index": 0, "ams_index": 3}])
            s.account([dict(self.ended(1, now), end_time=int(now) + 5)], lambda: black)
            self.assertEqual((s.waiting(), s.pending()), ([], []))

    def test_each_print_goes_to_the_spool_its_slot_had_then(self):
        now = time.time()
        with tempfile.TemporaryDirectory() as d:
            s = self.linked(d, now)
            s.link(4, 11, now - 5000)
            s.link(4, 11)  # saved again after the print: it was there all along
            s.link(4, 12, now - 3000)  # read by the app with the PC off, known here only now
            s.link(4, 10, now - 9000)  # an older one that gets here last does not replace it
            self.assertEqual(s.links(), {"4": 12})
            s.account([self.ended(1, now - 100, 1), self.ended(2, now - 4000, 2), self.ended(3, now - 7000, 3),
                       self.ended(4, now - 10000, 4)], lambda: [], True)
            self.assertEqual({p["job"]: p["spool"] for p in s.pending()}, {"1": 12, "2": 11, "3": 10})
            self.assertEqual([w["job"] for w in s.waiting()], ["4"])  # nothing was linked yet
            # a spool that moved on: a late link to where it was does not bring it back
            s.link(2, 12)
            s.link(4, 12, now - 50)
            self.assertEqual(s.links(), {"2": 12})


class V27Server(unittest.TestCase):
    def make(self, d):
        import k4server
        cfg = k4server.normalize_config({"recipes": [{"name": "r"}], "orca_path": os.path.join(d, "o.exe")},
                                        os.path.join(d, "trabajo"))
        return k4server, k4server.Jobs(cfg)

    def saved(self, jobs, d, name="pieza.stl"):
        g = os.path.join(d, "x.gcode")
        with open(g, "w") as f:
            f.write("G1 X1\n")
        return jobs.library.add(name, g, "", {"printer": "p"}, "PLA", "1h", [{"type": "PLA", "grams": 5}], [])

    def test_queue(self):
        with tempfile.TemporaryDirectory() as d:
            _, jobs = self.make(d)
            try:
                a, b = self.saved(jobs, d, "a.stl"), self.saved(jobs, d, "b.stl")
                jobs.queue_change("add", a)
                jobs.queue_change("add", b)
                jobs.queue_change("add", a)  # once only
                self.assertEqual([x["name"] for x in jobs.queue_items()], ["a", "b"])
                jobs.queue_change("up", b)
                self.assertEqual([x["id"] for x in jobs.queue_items()], [b, a])
                jobs.library.delete(b)  # gone from the library → gone from the queue
                self.assertEqual([x["id"] for x in jobs.queue_items()], [a])
                with self.assertRaises(ValueError):
                    jobs.queue_change("add", "123.456")
                self.assertEqual(jobs.queue_change("clear"), [])
                with self.assertRaises(ValueError):
                    jobs.queue_next()
            finally:
                jobs.close()

    def test_saved_go_to_cloud_and_leave_it(self):
        with tempfile.TemporaryDirectory() as d:
            _, jobs = self.make(d)
            try:
                uploaded, deleted = [], []

                class Cloud:
                    def upload_file(self, path, name, temporary=True):
                        uploaded.append((name, temporary))
                        return 4242

                    def delete_files(self, ids):
                        deleted.extend(ids)

                jobs.cloud = Cloud()
                a = self.saved(jobs, d)
                jobs.sync_saved_to_cloud()
                self.assertEqual(uploaded, [])  # no Anycubic account
                jobs.cfg["anycubic_token"] = "t"
                jobs.sync_saved_to_cloud()
                jobs.sync_saved_to_cloud()  # already there
                self.assertEqual(uploaded, [("x.gcode", False)])
                self.assertEqual(jobs.library.listing()[0]["cloud"], 4242)
                jobs.library.delete(a)
                for _ in range(50):
                    if deleted:
                        break
                    time.sleep(0.05)
                self.assertEqual(deleted, [4242])
            finally:
                jobs.close()

    def test_albums(self):
        with tempfile.TemporaryDirectory() as d:
            k4server, jobs = self.make(d)
            try:
                photo = os.path.join(d, "f.jpg")
                with open(photo, "wb") as f:
                    f.write(b"\xff\xd8 foto")
                jobs._album_add(("j1", "Pieza uno"), photo)
                time.sleep(1.1)
                jobs._album_add(("j1", "Pieza uno"), photo)
                albums = jobs.albums()
                self.assertEqual(len(albums), 1)
                self.assertEqual(albums[0]["name"], "Pieza uno")
                self.assertEqual(len(albums[0]["photos"]), 2)
                self.assertTrue(os.path.isfile(jobs.album_photo("j1", str(albums[0]["photos"][0]))))
                with self.assertRaises(ValueError):
                    jobs.album_photo("..", "1")
                for i in range(k4server.ALBUMS + 1):
                    jobs._album_add((f"k{i}", "x"), photo)
                self.assertEqual(len(jobs.albums()), k4server.ALBUMS)
            finally:
                jobs.close()


# ---- v28: model page links, Spoolman + Home Assistant (fakes), failure watch (fake frames) ----

class FakeHA:
    """A fake Home Assistant on 127.0.0.1: the WebSocket (auth + supervisor/api), Spoolman behind ingress (cookie
    ingress_session) and the REST states API."""
    TOKEN, ENTRY, SESSION = "tok-123", "/api/hassio_ingress/ENTRY", "sess-1"

    def __init__(self, spools=None):
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        import homeassist
        fake = self
        self.spools = spools or []
        self.states, self.uses, self.sessions, self.down = {}, [], 0, False

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _json(self, code, obj):
                data = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                if self.path == "/api/websocket":
                    return self.websocket()
                self.spoolman()

            def do_PUT(self):
                self.spoolman()

            def do_POST(self):
                if self.path.startswith("/api/states/"):
                    if self.headers.get("Authorization") != "Bearer " + fake.TOKEN:
                        return self._json(401, {"message": "no"})
                    body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                    fake.states[self.path.rsplit("/", 1)[1]] = body
                    return self._json(200, body)
                self.spoolman()

            def spoolman(self):
                if fake.down:
                    return self._json(502, {})
                if f"ingress_session={fake.SESSION}" not in self.headers.get("Cookie", ""):
                    return self._json(401, {})
                path = self.path.split(fake.ENTRY + "/api/v1", 1)[-1]
                if path == "/health":
                    return self._json(200, {"status": "healthy"})
                if path.startswith("/spool?"):
                    return self._json(200, fake.spools)
                if path.endswith("/use") and self.command == "PUT":
                    sid = int(path.split("/")[2])
                    grams = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["use_weight"]
                    if all(sp["id"] != sid for sp in fake.spools):
                        return self._json(404, {"message": f"No spool with ID {sid} found."})
                    fake.uses.append((sid, grams))
                    for sp in fake.spools:
                        if sp["id"] == sid:
                            sp["remaining_weight"] -= grams
                    return self._json(200, {})
                self._json(404, {})

            def websocket(self):
                import base64
                import hashlib
                key = self.headers["Sec-WebSocket-Key"]
                accept = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest())
                self.send_response(101)
                self.send_header("Upgrade", "websocket")
                self.send_header("Connection", "Upgrade")
                self.send_header("Sec-WebSocket-Accept", accept.decode())
                self.end_headers()
                self.wfile.flush()

                def send(obj):  # server frames are not masked
                    data = json.dumps(obj).encode()
                    head = bytes([0x81]) + (bytes([len(data)]) if len(data) < 126 else bytes([126]) + len(data).to_bytes(2, "big"))
                    self.wfile.write(head + data)
                    self.wfile.flush()

                def recv():
                    op, data = homeassist.ws_read(self.rfile.read)
                    return None if op == 8 else json.loads(data)
                send({"type": "auth_required"})
                msg = recv()
                if msg.get("access_token") != fake.TOKEN:
                    return send({"type": "auth_invalid"})
                send({"type": "auth_ok"})
                while True:
                    msg = recv()
                    if msg is None:
                        return
                    send({"type": "event", "id": 99})  # noise the client must skip
                    if msg.get("endpoint") == "/ingress/session":
                        fake.sessions += 1
                        send({"id": msg["id"], "type": "result", "success": True, "result": {"session": fake.SESSION}})
                    elif msg.get("endpoint", "").endswith("/info"):
                        send({"id": msg["id"], "type": "result", "success": True,
                              "result": {"ingress_entry": fake.ENTRY}})
                    else:
                        send({"id": msg["id"], "type": "result", "success": False, "error": {"message": "nope"}})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def spool(sid, material, colour, left, name="Negro"):
    return {"id": sid, "remaining_weight": left, "archived": False, "location": "",
            "filament": {"name": name, "material": material, "color_hex": colour, "vendor": {"name": "Marca"}}}


class HomeAssistantTest(unittest.TestCase):
    def test_websocket_frames(self):
        import homeassist
        for text in ("hola", "x" * 300, "y" * 70000):
            frame = homeassist.ws_frame(text)
            pos = [0]

            def read(n):
                pos[0] += n
                return frame[pos[0] - n:pos[0]]
            self.assertEqual(homeassist.ws_read(read), (1, text.encode()))

    def test_spoolman_at_its_own_address_without_home_assistant(self):
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        import homeassist
        import k4server
        seen = []

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _answer(self):
                size = int(self.headers.get("Content-Length") or 0)
                seen.append((self.command, self.path, self.headers.get("Cookie"), self.rfile.read(size)))
                body = {"/api/v1/health": {"status": "healthy"},
                        "/api/v1/spool?allow_archived=false": [spool(3, "PLA", "ffffff", 500)]}.get(self.path)
                if self.command == "PUT":
                    body = {"id": 3}
                data = json.dumps(body).encode()
                self.send_response(200 if body is not None else 404)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            do_GET = do_PUT = _answer

        srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            port = srv.server_address[1]
            cfg = {"spoolman_url": f"127.0.0.1:{port}/api/v1/"}
            ha = homeassist.from_config(cfg)
            self.assertEqual(ha.spoolman_url, f"http://127.0.0.1:{port}")
            self.assertTrue(ha.spoolman_ready)
            self.assertFalse(ha.configured)  # no HA: no sensors
            self.assertEqual(ha.spoolman("GET", "/spool?allow_archived=false")[0]["id"], 3)
            ha.spoolman("PUT", "/spool/3/use", {"use_weight": 12.5})
            self.assertEqual(seen[-1][:3], ("PUT", "/api/v1/spool/3/use", None))  # no ingress cookie
            self.assertEqual(json.loads(seen[-1][3]), {"use_weight": 12.5})
            with self.assertRaises(homeassist.HAError):
                ha.spoolman("GET", "/nothing")
            report = k4server.ha_report(cfg)
            self.assertTrue(report[0].startswith("Spoolman en http://127.0.0.1:"))
            self.assertTrue(report[-1].startswith("Spoolman: healthy ✔, 1 bobina"))
            with tempfile.TemporaryDirectory() as d:
                jobs = k4server.Jobs(k4server.normalize_config(
                    {**cfg, "recipes": [{"name": "r"}], "orca_path": os.path.join(d, "orca.exe")},
                    os.path.join(d, "trabajo")))
                try:
                    self.assertIsNotNone(jobs.stock(max_age=0))  # Spoolman works without Home Assistant
                    jobs.publish_sensors()  # and the HA sensors stay off without it
                finally:
                    jobs.close()
        finally:
            srv.shutdown()
            srv.server_close()
        stopped = homeassist.HomeAssistant("", "", spoolman_url=f"127.0.0.1:{port}")
        with unittest.mock.patch.object(homeassist, "RETRY_WAIT", (0, 0)), self.assertRaises(homeassist.HAOffline):
            stopped.spoolman("GET", "/health")

    def test_finished_notice_comes_before_the_sensors_and_survives_a_camera_error(self):
        import types
        import k4server
        order = []
        jobs = types.SimpleNamespace(
            closed=types.SimpleNamespace(wait=unittest.mock.Mock(side_effect=[False] * 4 + [True])),
            cfg={}, cloud=types.SimpleNamespace(list_projects=lambda: []), fail_alert=None, photo_time=0,
            ha=types.SimpleNamespace(spoolman_ready=False), _photo_later=lambda job: order.append("photo"),
            spools=types.SimpleNamespace(account=lambda *a: order.append("grams")),
            spoolman_tick=lambda: None, publish_sensors=lambda: order.append("sensors"),
            camera_snapshot=unittest.mock.Mock(side_effect=OSError("camera")), notice_photo=lambda p: p, picture_of=lambda name: "model.png",
            queue_items=lambda: [], _first_layer_done=lambda job: False)
        jobs._watch_job = lambda job, last: k4server.Jobs._watch_job(jobs, job, last)
        job = {"id": 7, "name": "pieza"}
        with unittest.mock.patch.object(k4server, "resolve_printer", lambda *a: types.SimpleNamespace(id=1)), \
                unittest.mock.patch.object(ac, "latest_job", side_effect=[{**job, "status": s} for s in (7, 1, 2, 2)]), \
                unittest.mock.patch.object(k4server, "log_exception", lambda *a: None), \
                unittest.mock.patch.object(k4server, "notify", lambda cfg, text, picture, camera, page="": order.append(
                    (text, picture))):
            k4server.Jobs._monitor(jobs)
        rest = ["grams", "sensors"]  # preparing (no photo), printing, finished (told once), still finished
        self.assertEqual(order, rest + ["photo"] + rest + [("🎉 Impresión terminada: pieza.", "model.png")] + rest + rest)

    def test_each_section_of_the_settings_window_has_its_own_check(self):
        import homeassist
        import k4server
        fake = FakeHA([spool(5, "PLA", "000000", 300)])
        cfg = {"ha_url": fake.url, "ha_token": fake.TOKEN}
        try:
            self.assertEqual(k4server.sensors_report(cfg), ["Home Assistant: token correcto ✔"])
            self.assertIn("apagados", k4server.sensors_report({**cfg, "ha_sensors": False})[0])
            self.assertIn("sin configurar", k4server.sensors_report({})[0])
            self.assertIn("no lo encuentro", k4server.spoolman_report({})[0])
            # Home Assistant is only for the sensors: never its old inventory, even before Spoolman starts
            ha = homeassist.from_config(cfg)
            self.assertEqual((ha.configured, ha.spoolman_ready), (True, False))
            with self.assertRaisesRegex(homeassist.HAError, "no está configurado"):
                ha.spoolman("GET", "/health")
            self.assertIn("no lo encuentro", k4server.spoolman_report(cfg)[0])
            self.assertEqual(k4server.spoolman_report({**cfg, "spoolman_in_ha": True})[0], "Spoolman en Home Assistant")
            self.assertIn("(¿token?)", k4server.sensors_report({**cfg, "ha_token": "otro"})[0])
        finally:
            fake.close()
        with unittest.mock.patch.object(homeassist, "RETRY_WAIT", (0, 0)):
            self.assertIn("no responde ahora", k4server.sensors_report(cfg)[0])
        self.assertEqual(homeassist.ha_address("x.ui.nabu.casa/"), "https://x.ui.nabu.casa")
        self.assertEqual(homeassist.ha_address("homeassistant.local:8123"), "http://homeassistant.local:8123")
        self.assertEqual(homeassist.ha_address("192.168.1.10:8123"), "http://192.168.1.10:8123")
        self.assertEqual(homeassist.ha_address("http://casa:8123/"), "http://casa:8123")

    def test_the_phone_gets_the_ha_token_only_to_reach_spoolman(self):
        import threading
        import urllib.request
        import k4server
        with tempfile.TemporaryDirectory() as d:
            for extra, url, token in (({}, "", ""), ({"spoolman_url": "http://localhost:7912"}, "", ""),
                                      ({"spoolman_in_ha": True}, "https://x.ui.nabu.casa", "secreto"),
                                      ({"spoolman_in_ha": True, "spoolman_url": "http://localhost:7912"}, "", "")):
                cfg = k4server.normalize_config({"recipes": [{"name": "r"}], "orca_path": os.path.join(d, "o.exe"),
                                                 "ha_url": "https://x.ui.nabu.casa", "ha_token": "secreto", **extra},
                                                os.path.join(d, "trabajo"))
                jobs = k4server.Jobs(cfg)
                srv = k4server._Server(("127.0.0.1", 0), k4server.make_handler(cfg, jobs))
                threading.Thread(target=srv.serve_forever, daemon=True).start()
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{srv.server_address[1]}/api/ha/access") as r:
                        o = json.loads(r.read())
                    self.assertEqual((o["url"], o["token"]), (url, token), extra)
                    self.assertEqual(bool(o["spoolman"]), "spoolman_url" in extra)
                finally:
                    srv.shutdown()
                    srv.server_close()
                    jobs.close()

    def test_spoolman_address_is_cleaned_and_given_to_the_phone(self):
        import homeassist
        self.assertEqual(homeassist.direct_url(""), "")
        self.assertEqual(homeassist._ipv4("http://localhost:7912"), "http://127.0.0.1:7912")  # 2 s faster on Windows
        self.assertEqual(homeassist._ipv4("http://localhost.casa:7912"), "http://localhost.casa:7912")
        self.assertEqual(homeassist.direct_url("localhost"), "http://localhost:7912")
        self.assertEqual(homeassist.direct_url("192.168.1.20:8000/"), "http://192.168.1.20:8000")
        self.assertEqual(homeassist.direct_url("https://spool.example.org"), "https://spool.example.org")
        self.assertEqual(homeassist.direct_url("http://nas/spoolman/api/v1"), "http://nas/spoolman")
        self.assertEqual(homeassist.for_phone("localhost:7912", "192.168.1.5:8765"), "http://192.168.1.5:7912")
        self.assertEqual(homeassist.for_phone("http://127.0.0.1:7912", "pc.tail1234.ts.net"),
                         "http://pc.tail1234.ts.net:7912")
        self.assertEqual(homeassist.for_phone("192.168.1.20", "192.168.1.5:8765"), "http://192.168.1.20:7912")
        self.assertEqual(homeassist.for_phone("", "192.168.1.5"), "")

    def test_spoolman_through_ingress_and_sensors(self):
        import homeassist
        fake = FakeHA([spool(1, "PLA", "000000", 800)])
        try:
            ha = homeassist.HomeAssistant(fake.url, fake.TOKEN)
            self.assertEqual(ha.spoolman("GET", "/health"), {"status": "healthy"})
            self.assertEqual(ha.spoolman("GET", "/spool?allow_archived=false")[0]["id"], 1)
            self.assertEqual(fake.sessions, 1)  # the session is reused
            fake.SESSION = "sess-2"  # HA forgot it: a new one is asked for once
            ha.spoolman("PUT", "/spool/1/use", {"use_weight": 12.5})
            self.assertEqual(fake.uses, [(1, 12.5)])
            self.assertEqual(fake.sessions, 2)
            pub = homeassist.Publisher(ha)
            status = {"online": True, "busy": True, "nozzle": 210, "bed": 60, "job": {
                "name": "gato.gcode", "state": "imprimiendo", "progress": 40, "remain_minutes": 75, "paused": False},
                "slots": [{"slot": 1, "loaded": True, "type": "PLA", "color": "#000000", "left": 800}]}
            self.assertEqual(pub.publish(status, "🎉 algo"), 8)
            self.assertEqual(fake.states["sensor.kobra4_progreso"]["state"], 40)
            self.assertEqual(fake.states["sensor.kobra4_tiempo_restante"]["state"], 75)
            self.assertEqual(fake.states["sensor.kobra4_ace"]["attributes"]["ranuras"][0]["gramos"], 800)
            self.assertEqual(pub.publish(status, "🎉 algo"), 0)  # nothing changed
            status["job"]["progress"] = 41
            self.assertEqual(pub.publish(status, "🎉 algo"), 1)
            with self.assertRaisesRegex(homeassist.HAError, "token"):
                homeassist.HomeAssistant(fake.url, "malo").spoolman("GET", "/health")
        finally:
            fake.close()

    def test_a_dropped_connection_is_tried_again(self):
        import homeassist
        import ssl
        fake = FakeHA([spool(1, "PLA", "000000", 800)])
        real, calls = homeassist.WebSocket, []

        def flaky(url):  # Nabu Casa dropped the TLS handshake once (seen on the real one)
            calls.append(url)
            if len(calls) == 1:
                raise ssl.SSLError("UNEXPECTED_EOF_WHILE_READING")
            return real(url)
        try:
            with unittest.mock.patch.object(homeassist, "WebSocket", flaky), \
                    unittest.mock.patch.object(homeassist.winhttp, "available", lambda: False), \
                    unittest.mock.patch.object(homeassist.time, "sleep", lambda s: None):
                ha = homeassist.HomeAssistant(fake.url, fake.TOKEN)
                self.assertEqual(ha.spoolman("GET", "/health"), {"status": "healthy"})
                self.assertEqual(len(calls), 2)
                calls.clear()
                with unittest.mock.patch.object(homeassist, "WebSocket", lambda url: (_ for _ in ()).throw(OSError("down"))):
                    with self.assertRaisesRegex(homeassist.HAError, "No se pudo conectar"):
                        homeassist.HomeAssistant(fake.url, fake.TOKEN).spoolman("GET", "/health")
        finally:
            fake.close()

    def test_a_closed_kept_connection_repeats_a_state_but_never_grams(self):
        import http.client
        import homeassist
        made = []

        class Conn:
            def __init__(self, *a, **k):
                self.sock, self.sent = None, 0
                made.append(self)

            def request(self, *a, **k):
                self.sock, self.sent = object(), self.sent + 1

            def getresponse(self):
                if self.sent > 1:  # closed by the server while it was idle
                    raise http.client.RemoteDisconnected("Remote end closed connection without response")
                return unittest.mock.Mock(status=200, read=lambda: b"{}")

            def close(self):
                self.sock = None
        with unittest.mock.patch.object(homeassist.http.client, "HTTPSConnection", Conn):
            ha = homeassist.HomeAssistant("https://ha.test", "tok")
            ha.set_state("sensor.kobra4_x", 1)
            ha.set_state("sensor.kobra4_x", 1)  # no error: sent again on a new connection
            self.assertEqual(len(made), 2)
            ha._ingress = ("/entry", "sess", homeassist.time.time())
            with self.assertRaises(homeassist.HAOffline):
                ha.spoolman("PUT", "/spool/1/use", {"use_weight": 5})
            self.assertEqual(len(made), 2)

    @unittest.skipUnless(sys.platform == "win32", "WinHTTP is Windows only")
    def test_windows_tls_takes_over_when_openssl_fails(self):
        import homeassist
        import ssl
        fake = FakeHA([spool(1, "PLA", "000000", 800)])
        switched = []

        def broken(url):  # Python's TLS keeps failing (seen on chema6785's PC with Nabu Casa)
            raise ssl.SSLError("UNEXPECTED_EOF_WHILE_READING")
        try:
            with unittest.mock.patch.object(homeassist, "WebSocket", broken):
                ha = homeassist.HomeAssistant(fake.url, fake.TOKEN)
                ha.on_native = switched.append
                self.assertEqual(ha.spoolman("GET", "/health"), {"status": "healthy"})
                self.assertTrue(ha._native_on())
                self.assertEqual(len(switched), 1)
                ha.spoolman("PUT", "/spool/1/use", {"use_weight": 2.5})
                self.assertEqual(fake.uses, [(1, 2.5)])
                ha.set_state("sensor.kobra4_x", 3)
                self.assertEqual(fake.states["sensor.kobra4_x"]["state"], 3)
                fake.down = True
                with self.assertRaises(homeassist.HAOffline):
                    ha.spoolman("GET", "/health")
        finally:
            fake.close()

    def test_stock_summary(self):
        import homeassist
        stock = homeassist.stock_summary([spool(1, "PLA", "000000", 700), spool(2, "PLA+", "050505", 100),
                                          spool(3, "PETG", "FF0000", 120, "Rojo"), spool(4, "PLA", "FFFFFF", 900)])
        groups = {(g["material"], g["color"]): g for g in stock["groups"]}
        self.assertEqual(groups[("PLA", "#000000")]["grams"], 800)  # PLA and PLA+ black together
        self.assertEqual([g["name"] for g in stock["shopping"]], ["Marca Rojo"])
        near = homeassist.same_kind(stock["spools"], "PLA", "#010101", {1})
        self.assertEqual([v["id"] for v in near], [2])
        # Anycubic's Brown and Texture Grey are close in RGB but are two colours
        stock = homeassist.stock_summary([spool(1, "PLA", "927968", 1000), spool(2, "PLA+", "75787B", 1000)])
        self.assertEqual(len(stock["groups"]), 2)
        self.assertEqual(homeassist.same_kind(stock["spools"], "PLA", "#927968"), [stock["spools"][0]])


class SpoolmanServer(V27Server):
    def test_link_use_low_stock_and_offline(self):
        import k4server
        fake = FakeHA([spool(5, "PLA", "000000", 300), spool(6, "PLA", "000000", 500), spool(7, "PETG", "FF0000", 900)])
        with tempfile.TemporaryDirectory() as d:
            cfg = k4server.normalize_config({"recipes": [{"name": "r"}], "orca_path": os.path.join(d, "o.exe"),
                                             "ha_url": fake.url, "ha_token": fake.TOKEN, "low_stock_grams": 250,
                                             "spoolman_in_ha": True},
                                            os.path.join(d, "trabajo"))
            jobs = k4server.Jobs(cfg)
            jobs.set_slot = lambda slot, material, colour: None  # no printer here
            try:
                self.assertEqual(jobs.link_spool(2, 5), {"links": {"2": 5}})
                with self.assertRaises(ValueError):
                    jobs.link_spool(1, 99)
                jobs.spools.remember("pieza.gcode", [{"paint_index": 0, "ams_index": 1}])
                project = {"id": 70, "print_status": 2, "end_time": int(time.time()) + 5, "gcode_name": "pieza.gcode",
                           "material": 0, "slice_result": json.dumps({"filament used [g]": [60]}),
                           "slice_param": json.dumps({"filament_type": "PLA"})}
                with unittest.mock.patch("library.project_usage", lambda p: {"usage": [{"type": "PLA", "grams": 60}]}):
                    self.assertTrue(jobs.spools.account([project]))
                fake.down = True  # Spoolman unreachable: the grams wait
                jobs.spoolman_tick()
                self.assertEqual(len(jobs.spools.pending()), 1)
                fake.down = False
                start = k4server.events_since(-1)["last"]
                jobs.spoolman_tick()
                self.assertEqual(fake.uses, [(5, 60.0)])
                self.assertEqual(jobs.spools.pending(), [])
                self.assertEqual(jobs._slot_left()["2"], 240)
                # 240 g of black PLA in the slot + 500 g on the shelf: no low-stock notice (740 g in all)
                self.assertFalse(any("🛒" in e["text"] for e in k4server.events_since(start)["events"]))
                # shelf spool counted at print time
                self.assertEqual(jobs._spares("2", [])[0], ("la bobina Marca Negro de la estantería", 500))
                fake.spools[1]["remaining_weight"] = 0
                jobs.spoolman_tick()
                jobs._stock_cache = (0.0, None)
                jobs.spoolman_tick()
                texts = [e["text"] for e in k4server.events_since(start)["events"] if "🛒" in e["text"]]
                self.assertEqual(len(texts), 1)  # once, not every minute
                self.assertIn("PLA", texts[0])
                fake.down = True
                stock = jobs.stock(max_age=0)
                self.assertFalse(stock.get("offline"))  # one drop: the copy of a moment ago, no warning
                with unittest.mock.patch.object(k4server, "STOCK_GRACE", 0):
                    stock = jobs.stock(max_age=0)
                self.assertTrue(stock["offline"])
                self.assertEqual(len(stock["spools"]), 3)  # the last copy (also for the app)
            finally:
                jobs.close()
                fake.close()

    def test_a_deleted_spool_does_not_hold_up_the_others(self):
        import homeassist
        import k4server
        fake = FakeHA([spool(4, "PLA", "212721", 1000), spool(3, "PLA", "89A84F", 1000)])
        with tempfile.TemporaryDirectory() as d:
            cfg = k4server.normalize_config({"recipes": [{"name": "r"}], "orca_path": os.path.join(d, "o.exe"),
                                             "ha_url": fake.url, "ha_token": fake.TOKEN, "spoolman_in_ha": True},
                                            os.path.join(d, "trabajo"))
            jobs = k4server.Jobs(cfg)
            slots = [{"slot": 3, "loaded": True, "type": "PLA", "color": "#89A84F"},
                     {"slot": 4, "loaded": True, "type": "PLA", "color": "#212721"}]
            jobs.printer_status = lambda max_age=0: {"online": True, "slots": slots}
            queue = [{"spool": 14, "grams": 29.4, "job": "1"}, {"spool": 3, "grams": 11.1, "job": "2"}]
            try:
                with jobs.spools.lock:
                    data = jobs.spools._load()
                    data.update(pending=list(queue), ace={"3": "PLA #89A84F", "4": "PLA #212721"},
                                spoolman={"3": {"id": 3, "set": 1}, "4": {"id": 15, "set": 1}})
                    jobs.spools._save(data)
                start = k4server.events_since(-1)["last"]
                jobs.spoolman_tick()
                self.assertEqual(fake.uses, [(3, 11.1)])
                self.assertEqual(jobs.spools.pending(), [])
                texts = [e["text"] for e in k4server.events_since(start)["events"]]
                self.assertTrue(any("29 g de la bobina 14" in x for x in texts), texts)
                # slot 4 was linked to a spool of the Spoolman there was before: now to the black one there is
                self.assertEqual(jobs.spools.links(), {"3": 3, "4": 4})
                # a spool added after the stock was read is missing from the copy, not from Spoolman: keep its link
                fake.spools.append(spool(8, "PLA", "212721", 1000))
                jobs.spools.link(4, 8)
                jobs.spoolman_tick()
                self.assertEqual(jobs.spools.links(), {"3": 3, "4": 8})
                # any other error keeps the grams waiting, without stopping the spools behind it
                with jobs.spools.lock:
                    data = jobs.spools._load()
                    data["pending"] = list(queue)
                    jobs.spools._save(data)
                sent = []

                def use(spool_id, grams):
                    if spool_id == 14:
                        raise homeassist.HAError("Spoolman respondió 500", 500)
                    sent.append(spool_id)
                self.assertEqual(jobs.spools.flush(use), (1, []))
                self.assertEqual((sent, jobs.spools.pending()), ([3], queue[:1]))
            finally:
                jobs.close()
                fake.close()

    def test_linking_a_slot_takes_the_grams_that_waited(self):
        import k4server
        fake = FakeHA([spool(4, "PLA", "212721", 1000), spool(3, "PLA", "89A84F", 1000)])
        with tempfile.TemporaryDirectory() as d:
            cfg = k4server.normalize_config({"recipes": [{"name": "r"}], "orca_path": os.path.join(d, "o.exe"),
                                             "ha_url": fake.url, "ha_token": fake.TOKEN, "spoolman_in_ha": True},
                                            os.path.join(d, "trabajo"))
            jobs = k4server.Jobs(cfg)
            jobs.set_slot = lambda slot, material, colour: None
            jobs.printer_status = lambda max_age=0: {"online": False, "slots": []}
            slots = [{"slot": 4, "loaded": True, "type": "PLA", "color": "#212721"}]

            def printed(pid, name="pieza"):
                jobs.spools.remember(name + ".gcode", [{"paint_index": 0, "ams_index": 3}])
                project = {"id": pid, "print_status": 2, "end_time": int(time.time()), "gcode_name": name + ".gcode",
                           "slice_result": json.dumps({"filament used [g]": [50]}),
                           "slice_param": json.dumps({"filament_type": "PLA"})}
                jobs.spools.account([project], lambda: slots, True)
            try:
                jobs.spools.account([], spoolman=True)
                printed(1)
                start = k4server.events_since(-1)["last"]
                jobs.spoolman_tick()
                jobs.spoolman_tick()
                texts = [e["text"] for e in k4server.events_since(start)["events"] if "Sin restar" in e["text"]]
                self.assertEqual(len(texts), 1)  # told once
                self.assertIn("50 g de la ranura 4 (pieza)", texts[0])
                jobs.link_spool(4, 3)  # the green one on its own: those grams were black
                self.assertEqual(len(jobs.spools.waiting()), 1)
                jobs.link_spool(4, 4)
                jobs.spoolman_tick()
                self.assertEqual((fake.uses, jobs.spools.waiting()), ([(4, 50.0)], []))
                # chosen by hand in the page: also those of another colour, or none
                jobs.link_spool(4, 0)
                printed(2)
                jobs.link_spool(4, 3, waiting=True)
                jobs.spoolman_tick()
                self.assertEqual(fake.uses[1:], [(3, 50.0)])
                jobs.link_spool(4, 0)
                printed(3)
                jobs.link_spool(4, 4, waiting=False)
                self.assertEqual((jobs.spools.waiting(), jobs.spools.pending()), ([], []))
                # a spool added by the app a moment ago is not in the copy of the stock
                jobs.stock(max_age=0)
                fake.spools.append(spool(8, "PLA", "212721", 1000))
                self.assertEqual(jobs.link_spool(4, 8)["links"], {"4": 8})
                with self.assertRaisesRegex(ValueError, "no está en Spoolman"):
                    jobs.link_spool(4, 99)
            finally:
                jobs.close()
                fake.close()

    def test_nfc_spool_waits_when_home_assistant_is_out_of_reach(self):
        import homeassist
        import k4server
        import nfc_spools
        fake = FakeHA([spool(5, "PLA", "D4B996", 1000)])
        tag = {"uid": "04AABBCC", "material": "PLA", "color": "#D4B996", "weight": 1000, "slot": 3}
        with tempfile.TemporaryDirectory() as d:
            cfg = k4server.normalize_config({"recipes": [{"name": "r"}], "orca_path": os.path.join(d, "o.exe"),
                                             "ha_url": fake.url, "ha_token": fake.TOKEN, "spoolman_in_ha": True},
                                            os.path.join(d, "trabajo"))
            jobs = k4server.Jobs(cfg)
            jobs.set_slot = lambda slot, material, colour: None
            added = []

            def add(spoolman, body):
                if fake.down:
                    raise homeassist.HAOffline("No se pudo conectar con Home Assistant: EOF")
                added.append(body["uid"])
                return {"spool": homeassist.spool_view(fake.spools[0]), "created": True}
            try:
                with unittest.mock.patch.object(nfc_spools, "add", add):
                    fake.down = True
                    answer = jobs.add_nfc_spool(dict(tag))
                    self.assertEqual((answer["queued"], answer["slot"]), (True, 3))
                    jobs.add_nfc_spool(dict(tag))  # read twice: still one in the queue
                    self.assertEqual(len(jobs.nfc_queue()), 1)
                    jobs.spoolman_tick()
                    self.assertEqual(len(jobs.nfc_queue()), 1)
                    fake.down = False
                    start = k4server.events_since(-1)["last"]
                    jobs.spoolman_tick()
                    self.assertEqual(jobs.nfc_queue(), [])
                    self.assertEqual(added, ["04AABBCC"])
                    self.assertEqual(jobs.spools.links(), {"3": 5})
                    self.assertTrue(any("estaba en espera" in e["text"] for e in k4server.events_since(start)["events"]))
                with self.assertRaises(ValueError):
                    jobs.add_nfc_spool({"uid": "", "material": ""})  # a bad tag is not queued
            finally:
                jobs.close()
                fake.close()

class V37Server(V27Server):
    def test_why_a_print_was_cancelled(self):
        import types
        import k4server
        for reason, status, want in (("User initiated", 3, "a mano"), ("0", 2, ""), (None, 3, ""), ("User initiated", 2, ""),
                                     ("Foreign Object Detected. Check Print Area is Clean.", 3, "algo en la cama"),
                                     ("Nozzle size mismatch, check nozzle settings", 3, "boquilla"),
                                     ("Something new", 3, "Something new")):
            job = {"id": 1, "printer_id": 9, "gcode_name": "x.gcode", "print_status": status, "reason": reason}
            self.assertIn(want, ac.cancel_reason(job))
            self.assertEqual(bool(want), bool(ac.cancel_reason(job)))
            self.assertEqual(ac.project_summary(job).get("reason", ""), ac.latest_job([job], "9")["reason"])
        jobs = types.SimpleNamespace(cfg={}, camera_snapshot=lambda album: "", notice_photo=lambda p: p, picture_of=lambda name: "", queue_items=lambda: [],
                                     local_camera=types.SimpleNamespace(ready=False, gives_photos=False))
        texts = []
        with unittest.mock.patch.object(k4server, "notify", lambda cfg, text, *a, **k: texts.append(text)):
            for reason in ("a mano", "la cama no está limpia", ""):
                k4server.Jobs._watch_job(jobs, {"id": 1, "name": "gato", "status": 3, "reason": reason}, (1, 1))
        self.assertEqual(texts, ["⏹️ Impresión cancelada a mano: gato.",
                                 "⏹️ Impresión cancelada: gato. Motivo: la cama no está limpia.",
                                 "⏹️ Impresión cancelada o fallida: gato."])

    def test_first_layer_notice_once_per_print(self):
        import k4server
        with tempfile.TemporaryDirectory() as d:
            _, jobs = self.make(d)
            try:
                told, photos = [], []
                jobs.first_layer_notice = lambda job: told.append(job["id"])
                jobs._photo_later = photos.append
                def see(job_id, layer, progress=0, status=1):
                    jobs.photo_time = time.time()  # not yet time for the usual photo
                    jobs._watch_job({"id": job_id, "name": "gato", "status": status, "layer": layer, "progress": progress}, None)
                    time.sleep(0.02)
                see("a", 40, 30)  # the server started with the print half done
                see("a", -1, 35)  # a gap in what the cloud says
                see("a", 45, 36)
                self.assertEqual(told, [])
                for layer in (-1, 0, 1, 1):
                    see("b", layer, status=6 if layer < 0 else 1)
                self.assertEqual(told, [])
                for layer in (2, 3, 1, 4):
                    see("b", layer)
                self.assertEqual(told, ["b"])
                jobs.cfg["first_layer_photo"] = False
                see("c", 1)
                see("c", 2)
                self.assertEqual((told, photos), (["b"], []))

                del jobs.first_layer_notice
                photo = os.path.join(d, "foto.jpg")
                with open(photo, "wb") as f:
                    f.write(b"\xff\xd8")
                start = k4server.events_since(-1)["last"]
                jobs.camera_snapshot = lambda album: photo
                jobs.first_layer_notice({"id": "b", "name": "gato"})
                jobs.camera_snapshot = lambda album: ""
                jobs.photo_time = 0
                jobs.closed.set()  # no wait before giving up
                jobs.first_layer_notice({"id": "b", "name": "gato"})
                got = k4server.events_since(start)["events"]
                self.assertEqual([(e["picture"], e["controls"], e["camera"]) for e in got], [(True, True, True), (False, True, True)])
                self.assertIn("Mira la foto", got[0]["text"])
                self.assertIn("No he podido", got[1]["text"])
            finally:
                jobs.close()

    def test_first_layer_notice_has_the_close_up_and_opens_the_photo(self):
        import base64
        with tempfile.TemporaryDirectory() as d:
            k4server, jobs = self.make(d)
            try:
                os.makedirs(jobs.cfg["work_dir"], exist_ok=True)

                def frame(near):
                    url = b"data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8 foto")
                    jobs.save_frame(url + b"\n\n" + (b"data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8 cerca") if near else b""))

                def snapshot(album):
                    frame(True)
                    jobs._album_add(album, jobs.photo_path())
                    return jobs.photo_path()

                jobs.camera_snapshot = snapshot
                start = k4server.events_since(-1)["last"]
                jobs.first_layer_notice({"id": "77", "name": "gato"})
                event = k4server.EVENTS[-1]
                self.assertGreater(event["id"], start)
                self.assertEqual(event["_picture"], jobs.near_path())
                stamp = jobs.albums()[0]["photos"][-1]
                self.assertEqual(event["page"], f"/?foto=77/{stamp}&cerca=1")
                self.assertEqual(jobs.photo_page("78"), "")  # another print's photo
                req = k4server.ntfy_request({"ntfy_topic": "t", "public_url": "https://pc.ts.net"}, "x", "", True, None, event["page"])
                self.assertIn("click=https%3A%2F%2Fpc.ts.net%2F%3Ffoto%3D77", req.full_url)
                frame(False)  # an old page without the close-up: the older one goes
                self.assertFalse(os.path.exists(jobs.near_path()))
            finally:
                jobs.close()

    def test_old_working_copies_go_and_the_rest_stays(self):
        import k4server
        # the server's own cleaning thread would sometimes get there first
        with tempfile.TemporaryDirectory() as d, unittest.mock.patch.object(k4server.Jobs, "_housekeeping", lambda self: None):
            k4server, jobs = self.make(d)
            try:
                work = jobs.cfg["work_dir"]
                def put(*parts, days=0):
                    path = os.path.join(work, *parts)
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                    with open(path, "wb") as f:
                        f.write(b"x" * 10)
                    when = time.time() - days * 86400
                    os.utime(path, (when, when))
                    if len(parts) > 2:
                        os.utime(os.path.dirname(path), (when, when))
                    return path
                old = [put("entrada", "1", "a.stl", days=31), put("gcode", "1", "a.gcode", days=40), put("previews", "1.png", days=31)]
                used = put("entrada", "2", "b.stl", days=90)
                keep = [used, put("entrada", "3", "c.stl", days=29), put("fotos", "j1", "1.jpg", days=90),
                        put("errores.log", days=90)]
                saved = self.saved(jobs, d)
                own = jobs.library.gcode_path(jobs.library.get(saved))
                os.utime(own, (1, 1))
                jobs.history.append({"id": "x", "_model": used})
                self.assertEqual(jobs.clean_work(), 30)
                self.assertEqual([p for p in old if os.path.exists(p)], [])
                self.assertFalse(os.path.exists(os.path.dirname(old[0])))
                self.assertEqual([p for p in keep + [own] if not os.path.exists(p)], [])
                self.assertEqual(jobs.clean_work(), 0)
                jobs.cfg["keep_gcode"] = True
                kept = put("gcode", "9", "z.gcode", days=99)
                self.assertEqual((jobs.clean_work(), os.path.exists(kept)), (0, True))
            finally:
                jobs.history.clear()
                jobs.close()

    @staticmethod
    def sliced(path, grams):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write("; HEADER_BLOCK_START\n; total layer number: 2\n; HEADER_BLOCK_END\nG1 X1 Y1 E1\n" +
                    f"; filament used [g] = {grams}\n; total filament used [g] = {sum(map(float, grams.split(',')))}\n; estimated printing time (normal mode) = 1h 2m 3s\n"
                    "; CONFIG_BLOCK_START\n; filament_type = PLA;PLA\n; filament_colour = #000000;#FF0000\n"
                    '; print_settings_id = "0.20mm Standard @Anycubic Kobra 4 0.4 nozzle"\n; CONFIG_BLOCK_END\n')
        return path

    def test_which_gcode_orca_sent(self):
        import orca_bridge
        with tempfile.TemporaryDirectory() as d:
            meta = os.path.join(d, "orcaslicer_model", "Wed_Dec_30", "17_56_29#1340#32", "Metadata")
            one, two = (self.sliced(os.path.join(meta, f".1340.{i}.gcode"), g) for i, g in ((0, "12.34"), (1, "3.10, 9.90")))
            self.sliced(os.path.join(meta, "otro.txt"), "12.34")
            with unittest.mock.patch.object(tempfile, "gettempdir", lambda: d):
                self.assertEqual(sorted(ORCA_GCODES()), [one, two])
            self.assertEqual(orca_bridge.pick_gcode([one, two], 12.3412), one)
            self.assertEqual(orca_bridge.pick_gcode([one, two, os.path.join(d, "no.gcode")], 13.0), two)
            self.assertEqual(orca_bridge.pick_gcode([one, two], 11.5), "")  # two plates and neither fits: no guess
            self.assertEqual(orca_bridge.pick_gcode([two], 11.5), two)  # the only plate, without part of the purge
            self.assertEqual(orca_bridge.pick_gcode([two], 40), "")
            os.utime(one, (1000, 1000))
            again = self.sliced(os.path.join(meta, ".1340.7.gcode"), "12.34")  # sliced again: the newest
            self.assertEqual(orca_bridge.pick_gcode([again, one, two], 12.34), again)

    def test_print_sent_from_orca_stays_in_saved_prints(self):
        with tempfile.TemporaryDirectory() as d:
            k4server, jobs = self.make(d)
            try:
                jobs._sync_later = lambda delay=0: None
                jobs._spending_cache = (time.time(), [])
                jobs.printer_status = lambda max_age=8.0: {"slots": [{"slot": 1, "loaded": True, "type": "PLA", "color": "#000000"}]}
                plate = self.sliced(os.path.join(d, "t", ".1.0.gcode"), "12.34")
                with open(plate, "rb") as f:
                    before = f.read()
                self.assertTrue(jobs.orca_review({"gcode": plate})["ok"])
                use = {"grams": [12.341], "map": [{"paint_index": 0, "ams_index": 0}]}

                def send(name, ask=True):
                    if ask:
                        jobs.orca_check(use)
                    running = threading.active_count()
                    jobs.orca_sent({"name": name, "map": use["map"]})
                    end = time.time() + 20
                    while threading.active_count() > running and time.time() < end:
                        time.sleep(0.02)
                send("Peine v1.2")
                items = jobs.library.listing()
                self.assertEqual([(i["name"], i["label"], i["grams"], i["printed"]) for i in items],
                                 [("Peine v1.2", "OrcaSlicer · 0.20mm Standard", 12.3, 1)])
                self.assertIn("12.34 g", items[0]["summary"])
                send("Peine v1.2")  # printed again: still one, counted twice
                self.assertEqual([i["printed"] for i in jobs.library.listing()], [2])
                send("pa_line_calib_mode")
                send("Otra", ask=False)  # Orca's dialog did not ask before: no idea which plate it is
                self.assertEqual(len(jobs.library.listing()), 1)
                with open(plate, "rb") as f:
                    self.assertEqual(f.read(), before)  # Orca's own file is only read
                job = jobs.add_saved(jobs.library.listing()[0]["id"])
                self.assertTrue(job["ready"])
                self.assertEqual(os.path.basename(job["_gcode"]), "Peine v1.2.gcode")
            finally:
                jobs.close()


class OrcaBridgeTest(V27Server):
    def test_review_for_the_orca_plugin(self):
        with tempfile.TemporaryDirectory() as d:
            _, jobs = self.make(d)
            try:
                self.assertFalse(jobs.orca_review({"gcode": os.path.join(d, "nada.gcode")})["ok"])
                self.assertFalse(jobs.orca_review({"gcode": os.path.join(d, "config.json")})["ok"])
                path = os.path.join(d, "pieza.gcode")
                with open(path, "w", encoding="utf-8") as f:
                    f.writelines(fake_gcode(speed=55, limit=2))  # outer wall in a VFA band, flow over the limit
                answer = jobs.orca_review({"gcode": path})
                self.assertTrue(answer["ok"])
                self.assertGreaterEqual(answer["warns"], 1)
                self.assertTrue(answer["fix"])
                self.assertTrue(all(isinstance(v, str) for v in answer["fix"].values()))
                self.assertEqual(set(answer["checks"][0]), {"level", "title", "detail", "fix_label"})
                self.assertEqual(answer["slots"], [1])
            finally:
                jobs.close()

    def test_used_slots_of_a_gcode(self):
        import gcode_check
        self.assertEqual(gcode_check.used_slots(["; HEADER_BLOCK_START\n", "; filament: 3,1\n", "T1\n"]), [1, 3])
        self.assertEqual(gcode_check.used_slots(["T3\n", "G1 X1\n", "T0 ; back\n", "TIMELAPSE_TAKE_FRAME\n"]), [1, 4])
        self.assertEqual(gcode_check.used_slots(["G1 X1\n"]), [1])

    def test_orca_plugin_fixes_only_the_filaments_in_use_and_asks_to_slice_again(self):
        sys.modules.setdefault("orca", unittest.mock.MagicMock())
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "orca_plugin"))
        try:
            import kobra4_review_any as plugin
        finally:
            sys.path.pop(0)
        names = ["PLA A", "PLA B", "PLA A", "PETG"]
        self.assertEqual(plugin.fix_slots(names, [3]), [3])
        self.assertEqual(plugin.fix_slots(names, [1, 3, 4]), [1, 4])
        self.assertEqual(plugin.fix_slots(names, None), [1, 2, 4])  # a server before v43
        self.assertEqual(plugin.fix_slots(names, [9]), [1, 2, 4])

        class Base:  # Orca's own class is a mock here, and so is anything that inherits from it
            pass
        with open(plugin.__file__, encoding="utf-8") as f:
            source = f.read()
        host = unittest.mock.MagicMock()
        host.script.ScriptPluginCapabilityBase = host.base = Base
        host.plugin = lambda cls: cls
        space = {"__name__": "plugin_under_test"}
        with unittest.mock.patch.dict(sys.modules, {"orca": host}):
            exec(compile(source, plugin.__file__, "exec"), space)
        bundle = host.host.preset_bundle.return_value
        bundle.prints.get_edited_preset.return_value.config_keys.return_value = []
        bundle.filaments.get_edited_preset.return_value.config_keys.return_value = ["slow_down_min_speed"]
        bundle.current_filament_preset_names.return_value = names
        result = {"ok": True, "checks": [], "fix": {"slow_down_min_speed": "10"}, "slots": [2]}
        space["ask_server"] = lambda path: result
        state, review = space["_state"], space["Kobra4Review"]()
        review.panel = unittest.mock.MagicMock()
        last = lambda: review.panel.post.call_args[0][0]["status"]
        review.review("a.gcode", False)
        self.assertNotIn("antes del arreglo", last())
        begin = host.host.preset.filament.begin_update
        begin.side_effect = RuntimeError("canceled")
        review.apply_fix()
        self.assertFalse(state["stale"])  # nothing changed: the G-code is still good
        begin.side_effect = None
        begin.reset_mock()
        review.apply_fix()
        begin.assert_called_once_with(2)
        self.assertIn("Vuelve a laminar", last())
        review.review("a.gcode", False)  # "Revisar otra vez" without slicing
        self.assertIn("antes del arreglo", last())
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "b.gcode")
            with open(path, "w") as f:
                f.write("G1\n")
            event = host.LifecycleEvent.GCodeExportFinished
            with unittest.mock.patch.object(space["threading"], "Thread"):
                review.on_lifecycle_event(event, unittest.mock.MagicMock(code=host.LifecycleEvtCode.Ok, msg=path))
        review.review(path, False)  # sliced again
        self.assertNotIn("antes del arreglo", last())

    def test_orca_plugin_splits_fixes_by_preset(self):
        sys.modules.setdefault("orca", unittest.mock.MagicMock())
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "orca_plugin"))
        try:
            import kobra4_review_any as kobra4_review
        finally:
            sys.path.pop(0)
        process, filament, unknown = kobra4_review.split_fix(
            {"outer_wall_speed": 70, "fan_min_speed": "40", "nada": 1}, {"outer_wall_speed"}, {"fan_min_speed"})
        self.assertEqual((process, filament, unknown), ({"outer_wall_speed": "70"}, {"fan_min_speed": "40"}, ["nada"]))
        self.assertIn("todo bien", kobra4_review.summary({"ok": True, "checks": [{"level": "ok", "title": "x"}]}))
        self.assertIn("1 aviso", kobra4_review.summary({"ok": True, "checks": [{"level": "warn", "title": "Caudal"}]}))
        self.assertIn("no está abierto", kobra4_review.ask_server("x.gcode")["error"]) if not os.path.exists(
            kobra4_review.BRIDGE) else None

    def test_check_tells_what_each_slot_lacks_and_sent_remembers_the_slots(self):
        with tempfile.TemporaryDirectory() as d:
            _, jobs = self.make(d)
            try:
                jobs.printer_status = lambda max_age=8.0: {"slots": [
                    {"slot": 1, "loaded": True, "type": "PLA", "color": "#FF0000"},
                    {"slot": 2, "loaded": True, "type": "PETG", "color": "#000000"},
                    {"slot": 3, "loaded": True, "type": "PLA", "color": "#FFFFFF"}]}
                jobs._spending_cache = (time.time(), [])  # no history pages read in a test
                jobs.spools.set(1, 100)  # 100 g typed for slot 1; slot 2 unknown
                body = {"grams": [150, 20, 0], "map": [{"paint_index": 0, "ams_index": 0},
                                                       {"paint_index": 1, "ams_index": 1},
                                                       {"paint_index": 2, "ams_index": 2}, {"bad": 1}]}
                answer = jobs.orca_check(body)
                self.assertEqual([(s["slot"], s["need"], s["left"], s["short"]) for s in answer["slots"]],
                                 [(1, 150, 100, True), (2, 20, None, False)])  # slot 3 takes nothing
                self.assertEqual(len(answer["problems"]), 1)
                self.assertIn("ranura 1", answer["problems"][0])
                self.assertFalse(answer["spoolman"])
                self.assertEqual(answer["month"]["prints"], 0)

                jobs.orca_sent({"name": "pieza.gcode", "map": body["map"]})
                self.assertEqual(jobs.spools._load()["maps"]["pieza"]["map"], {"0": 1, "1": 2, "2": 3})

                def expired(max_age=8.0):
                    raise RuntimeError("Anycubic rechazó el token")
                jobs.printer_status = expired  # Orca still gets this month and the reason, not an error
                answer = jobs.orca_check(body)
                self.assertEqual(answer["slots"], [])
                self.assertIn("rechazó el token", answer["notes"][0])
                self.assertEqual(answer["month"]["prints"], 0)

                import anycubic_cloud
                saved = []
                jobs.on_token = saved.append
                with unittest.mock.patch.object(anycubic_cloud.Client, "list_printers", return_value=[]):
                    self.assertTrue(jobs.orca_login({"token": "t" * 30})["changed"])  # Orca's new login
                    self.assertFalse(jobs.orca_login({"token": "t" * 30})["changed"])  # already in use
                with unittest.mock.patch.object(anycubic_cloud.Client, "list_printers", side_effect=RuntimeError("expired")):
                    self.assertFalse(jobs.orca_login({"token": "x" * 30})["ok"])  # a dead one is not taken
                self.assertEqual((jobs.cfg["anycubic_token"], saved), ("t" * 30, ["t" * 30]))
            finally:
                jobs.close()

    def test_only_orca_on_this_pc_gets_in_with_the_token(self):
        import http.client
        import threading
        import k4server
        import orca_bridge
        with tempfile.TemporaryDirectory() as d:
            cfg = k4server.normalize_config({"recipes": [{"name": "r"}], "orca_path": os.path.join(d, "orca.exe"),
                                             "web": {"port": 0, "host": "127.0.0.1", "password": "1234"}},
                                            os.path.join(d, "trabajo"))
            jobs = k4server.Jobs(cfg)
            server = k4server.make_server(cfg, jobs)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                with open(orca_bridge.path_for(cfg), encoding="utf-8") as f:
                    token = json.load(f)["token"]
                port = server.server_address[1]

                def call(method, path, headers=None, body=b"{}"):
                    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
                    c.request(method, path, body=body if method == "POST" else None, headers=headers or {})
                    r = c.getresponse()
                    r.read()
                    c.close()
                    return r.status, r.getheader("Set-Cookie") or ""

                sent = json.dumps({"name": "a.gcode", "map": [{"paint_index": 0, "ams_index": 0}]}).encode()
                self.assertEqual(call("POST", "/api/orca/sent", {orca_bridge.HEADER: token}, sent)[0], 200)
                self.assertEqual(call("POST", "/api/orca/sent", {orca_bridge.HEADER: "otro"}, sent)[0], 401)
                # the token opens only the bridge's routes, not the rest of the API
                self.assertEqual(call("GET", "/api/spools", {orca_bridge.HEADER: token})[0], 401)
                status, cookie = call("GET", "/orca?t=" + token)
                self.assertEqual(status, 303)
                self.assertIn(k4server.COOKIE, cookie)
                self.assertEqual(call("GET", "/orca?t=otro")[1], "")
            finally:
                server.shutdown()
                server.server_close()
                jobs.close()
            self.assertFalse(os.path.exists(orca_bridge.path_for(cfg)))  # gone when the server closes


class OrcaPresets(unittest.TestCase):
    """Filament presets from Spoolman and their calibration (orca_presets + the Orca plugin)."""

    def spools(self):
        black = {"id": 15, "name": "PLA Black", "material": "PLA", "color_hex": "212721", "vendor": {"name": "Anycubic"},
                 "settings_extruder_temp": 210, "settings_bed_temp": 60, "price": 18, "weight": 1000, "density": 1.24,
                 "extra": {"orca": json.dumps(json.dumps({"*": {"filament_flow_ratio": "0.98"},
                                                          "Kobra 4": {"pressure_advance": "0.04"}}))}}
        tpu = {"id": 3, "name": "TPU", "material": "TPU", "color_hex": "FFFFFF", "vendor": {"name": "Marca"}}
        return [{"id": 1, "remaining_weight": 300, "filament": black}, {"id": 2, "remaining_weight": 900, "filament": black},
                {"id": 3, "remaining_weight": 500, "filament": tpu},
                {"id": 4, "remaining_weight": 50, "filament": tpu, "archived": True}]

    def test_entries_group_spools_by_filament_with_calibration(self):
        import orca_presets
        entries = orca_presets.filament_entries(self.spools(), {"TPU": 30.0}, "Kobra 4")
        self.assertEqual([(e["filament_id"], e["spools"], e["grams"]) for e in entries], [(15, [1, 2], 1200), (3, [3], 500)])
        black, tpu = entries
        self.assertEqual((black["nozzle"], black["bed"], black["cost_kg"], black["color"]), (None, None, 18.0, "#212721"))
        self.assertEqual(black["calibration"], {"filament_flow_ratio": "0.98", "pressure_advance": "0.04"})
        self.assertEqual(tpu["cost_kg"], 30.0)  # no price in Spoolman: the page's price per material
        self.assertEqual(orca_presets.filament_entries(self.spools(), {}, "Otra")[0]["calibration"],
                         {"filament_flow_ratio": "0.98"})  # another printer only gets "*"

    def test_anycubic_spools_keep_the_temperatures_of_their_profile(self):
        import orca_presets
        keeps = orca_presets.keeps_profile_temps
        for vendor, material, want in (("Anycubic", "PLA", True), ("anycubic", "PLA+", True), ("Anycubic", "PLA Silk", True),
                                       ("Anycubic", "PC", False), ("Sunlu", "PLA", False), ("", "PLA", False)):
            self.assertEqual(keeps(vendor, material), want, (vendor, material))
        folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "resources", "profiles", "Anycubic",
                              "filament")
        if os.path.isdir(folder):
            for base in orca_presets.ANYCUBIC_BASES:
                self.assertTrue(os.path.isfile(os.path.join(folder, f"Anycubic {base} @Anycubic Kobra 4 0.4 nozzle.json")), base)
        spools = self.spools()
        spools[0]["filament"]["vendor"]["name"] = "Sunlu"  # another brand: the ones in Spoolman
        entry = orca_presets.filament_entries(spools, {}, "Kobra 4")[0]
        self.assertEqual((entry["nozzle"], entry["bed"]), (210, 60))

    def test_calibration_is_saved_per_printer(self):
        import orca_presets
        filament = self.spools()[0]["filament"]
        extra = orca_presets.with_calibration(filament, "Kobra 4", {"pressure_advance": 0.05, "nada": 1,
                                                                    "filament_max_volumetric_speed": "15"})
        saved = orca_presets.read_calibration({"extra": {"orca": extra}})
        self.assertEqual(saved["Kobra 4"], {"pressure_advance": "0.05", "filament_max_volumetric_speed": "15"})
        self.assertEqual(saved["*"], {"filament_flow_ratio": "0.98"})
        self.assertEqual(orca_presets.read_calibration({"extra": {"orca": "no es json"}}), {})

    def test_jobs_routes(self):
        import k4server
        import orca_presets
        spools = self.spools()
        calls = []

        def spoolman(method, path, body=None):
            calls.append((method, path))
            if path.startswith("/spool"):
                return spools
            if path == "/filament/15":
                if method == "PATCH":
                    spools[0]["filament"].update(body)
                return spools[0]["filament"]
            if path.startswith("/field/filament"):
                return [] if method == "GET" else {}
            raise AssertionError(path)
        jobs = unittest.mock.MagicMock()
        jobs.ha.configured = True
        jobs.ha.spoolman = spoolman
        jobs.library.prices.return_value = {}
        answer = k4server.Jobs.orca_spools(jobs, {"printer": "Kobra 4"})
        self.assertEqual(len(answer["filaments"]), 2)
        self.assertFalse(k4server.Jobs.orca_calibration(jobs, {"values": {"pressure_advance": "0.04"}})["ok"])
        answer = k4server.Jobs.orca_calibration(jobs, {"filament_id": 15, "printer": "Kobra 4",
                                                       "values": {"pressure_advance": "0.06"}})
        self.assertEqual(answer, {"ok": True, "saved": ["pressure_advance"]})
        self.assertIn(("POST", "/field/filament/orca"), calls)
        self.assertEqual(orca_presets.read_calibration(spools[0]["filament"])["Kobra 4"], {"pressure_advance": "0.06"})

    def test_plugin_builds_the_bundle(self):
        sys.modules.setdefault("orca", unittest.mock.MagicMock())
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "orca_plugin"))
        try:
            import kobra4_review_any as plugin
        finally:
            sys.path.pop(0)
        import orca_presets
        self.assertEqual(plugin.CAL_KEYS, orca_presets.CAL_KEYS)
        self.assertEqual(plugin.base_candidates("TPU", "0.4")[0], "Anycubic TPU for ACE @Anycubic Kobra 4 0.4 nozzle")
        self.assertIn("Anycubic PLA @Anycubic Kobra 4 0.4 nozzle", plugin.base_candidates("PLA+", "0.4"))
        entry = orca_presets.filament_entries(self.spools(), {}, "Kobra 4")[0]
        data = plugin.preset_json(entry, "Anycubic PLA @Anycubic Kobra 4 0.4 nozzle")
        self.assertEqual(data["name"], "Spoolman · Anycubic PLA Black")
        self.assertEqual(data["version"], "2.6.0.0")  # Orca drops a user preset without one
        self.assertNotIn("nozzle_temperature", data)  # an Anycubic spool: its profile's temperatures
        self.assertNotIn("textured_plate_temp", data)
        self.assertEqual(data["filament_cost"], ["18"])
        data2 = plugin.preset_json(dict(entry, nozzle=210, bed=60), "Generic PLA+ @Anycubic Kobra 4 0.4 nozzle")
        self.assertEqual((data2["nozzle_temperature"], data2["textured_plate_temp"]), (["210"], ["60"]))
        self.assertEqual(data["pressure_advance"], ["0.04"])
        self.assertEqual(plugin.filament_id_of(data["filament_notes"][0]), 15)
        self.assertIsNone(plugin.filament_id_of('"Mi nota"'))
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "OrcaSlicer.conf"), "w", encoding="utf-8") as f:
                f.write('{"app": {"preset_folder": "1234"}}\n# MD5 checksum 00\n')
            self.assertTrue(plugin.bundle_dir(d).endswith(os.path.join("user", "1234", "_local", "kobra4_spoolman")))
            target = plugin.bundle_dir(d)
            os.makedirs(os.path.join(target, "filament"))
            open(os.path.join(target, "filament", "Spoolman · Vieja.json"), "w").close()
            plugin.write_bundle(target, [data])
            self.assertEqual(os.listdir(os.path.join(target, "filament")), ["Spoolman · Anycubic PLA Black.json"])
            with open(os.path.join(target, "bundle_metadata.json"), encoding="utf-8") as f:
                self.assertEqual(json.load(f)["id"], "kobra4_spoolman")


class NfcSpools(unittest.TestCase):
    TAG = {"uid": "04ab12", "sku": "AHPLSL-101", "material": "PLA+", "color": "#89A84F", "nozzle": [200, 210], "bed": [50, 60],
           "diameter": 1.75, "length": 330, "weight": 1000}

    class Spoolman:
        """Spoolman's REST API in memory."""
        def __init__(self, fields=True):
            self.vendors, self.filaments, self.spools, self.fields, self.calls = [], [], [], [], []
            self.allow_fields = fields

        def __call__(self, method, path, body=None):
            import homeassist
            self.calls.append((method, path.split("?")[0]))
            if path.startswith("/spool") and method == "GET":
                return self.spools
            if path == "/vendor":
                if method == "POST":
                    self.vendors.append({"id": len(self.vendors) + 1, **body})
                    return self.vendors[-1]
                return self.vendors
            if path == "/filament":
                if method == "POST":
                    vendor = next(v for v in self.vendors if v["id"] == body["vendor_id"])
                    self.filaments.append({"id": len(self.filaments) + 1, "vendor": vendor, **body})
                    return self.filaments[-1]
                return self.filaments
            if path.startswith("/filament/") and method == "PATCH":
                filament = next(f for f in self.filaments if f["id"] == int(path.rsplit("/", 1)[1]))
                filament.update(body)
                return filament
            if path.startswith("/field/spool"):
                if not self.allow_fields:
                    raise homeassist.HAError("Spoolman respondió 404")
                if method == "POST":
                    self.fields.append({"key": path.rsplit("/", 1)[1], **body})
                return self.fields
            if path == "/spool" and method == "POST":
                filament = next(f for f in self.filaments if f["id"] == body["filament_id"])
                self.spools.append({"id": 100 + len(self.spools), "filament": filament, **body})
                return self.spools[-1]
            raise AssertionError(path)

    def test_a_tag_adds_its_spool_once(self):
        import nfc_spools
        sm = self.Spoolman()
        first = nfc_spools.add(sm, {**self.TAG, "left": "800"})
        self.assertTrue(first["created"])
        self.assertEqual((first["spool"]["material"], first["spool"]["color"], first["spool"]["left"]),
                         ("PLA+", "#89A84F", 800))
        self.assertEqual(sm.vendors[0]["name"], "Anycubic")
        f = sm.filaments[0]
        self.assertEqual((f["name"], f["color_hex"], f["density"], f["settings_extruder_temp"], f["weight"]),
                         ("PLA+ Spring Leaf", "89A84F", 1.24, 205, 1000))  # Anycubic's own name
        self.assertEqual(f["article_number"], "AHPLSL-101")
        self.assertEqual(json.loads(sm.spools[0]["extra"]["nfc"]), "04AB12")
        self.assertIn("NFC 04AB12", sm.spools[0]["comment"])

        again = nfc_spools.add(sm, self.TAG)  # the same tag: found, not added twice
        self.assertFalse(again["created"])
        self.assertEqual(again["spool"]["id"], first["spool"]["id"])
        self.assertEqual(len(sm.spools), 1)

        other = nfc_spools.add(sm, {**self.TAG, "uid": "04CD"})  # a second spool of the same colour
        self.assertTrue(other["created"])
        self.assertEqual(other["spool"]["left"], 1000)  # no grams given: a full spool
        self.assertEqual(len(sm.filaments), 1)  # its filament is reused
        self.assertEqual(len(sm.vendors), 1)

    def test_anycubic_colours_keep_their_own_names(self):
        import nfc_spools
        sm = self.Spoolman()
        nfc_spools.add(sm, {**self.TAG, "uid": "01", "material": "PLA", "color": "#FF7F32"})
        nfc_spools.add(sm, {**self.TAG, "uid": "02", "material": "PLA", "color": "#FFC196"})
        nfc_spools.add(sm, {**self.TAG, "uid": "03", "material": "PLA", "color": "#927968"})
        nfc_spools.add(sm, {**self.TAG, "uid": "04", "material": "PLA", "color": "#123456"})  # not Anycubic's
        self.assertEqual([f["name"] for f in sm.filaments],
                         ["PLA Orange", "PLA Peach Pink", "PLA Brown", "PLA " + nfc_spools.colour_name("#123456")])
        # Filaments added before the names were known get them, unless the user renamed them
        sm.filaments[0]["name"], sm.filaments[1]["name"] = "PLA Naranja", "Mi naranja"
        self.assertEqual(nfc_spools.rename_filaments(sm), 1)
        self.assertEqual([f["name"] for f in sm.filaments[:2]], ["PLA Orange", "Mi naranja"])
        self.assertEqual(nfc_spools.rename_filaments(sm), 0)

    def test_an_old_spoolman_without_extra_fields_still_finds_the_tag(self):
        import nfc_spools
        sm = self.Spoolman(fields=False)
        nfc_spools.add(sm, self.TAG)
        self.assertNotIn("extra", sm.spools[0])
        self.assertFalse(nfc_spools.add(sm, self.TAG)["created"])  # through the comment

    def test_bad_tags_are_refused(self):
        import nfc_spools
        with self.assertRaises(ValueError):
            nfc_spools.tag_of({"uid": "04AB"})
        tag = nfc_spools.tag_of({"uid": "04ab", "material": "PETG", "weight": 99999, "nozzle": [300, 200]})
        self.assertEqual((tag["weight"], tag["nozzle"], tag["color"]), (1000, None, "#FFFFFF"))
        self.assertEqual(nfc_spools.colour_name("#050505"), "Negro")


class FailWatchTest(unittest.TestCase):
    def scene(self, rng, dx=0, blob=0, head=None):
        """A fake camera frame like the Kobra 4's: the bed seen from the side (top left) moved dx cells left-right
        over a still background, a printed block on it, the head somewhere and a tangle of `blob` cells."""
        import failwatch
        w, h = failwatch.GRID_W, failwatch.GRID_H
        grid = []
        for y in range(h):
            row = []
            for x in range(w):
                xx = x - dx
                on_bed = 8 <= y < 22 and 0 <= xx < 34
                bed = 40 + (xx * 5) % 9 + (60 if 14 <= xx < 22 and 6 <= y < 12 else 0)
                v = bed if on_bed else 150 + y + (x * 3) % 7
                row.append(v + rng.randint(-4, 4))
            grid.append(row)
        if head:
            hx, hy = head
            for y in range(hy, min(h, hy + 6)):
                for x in range(hx, min(w, hx + 6)):
                    grid[y][x] = 20
        cx, cy = 18 + dx, 13
        for i in range(blob):
            x, y = cx + rng.randint(-4 - blob // 80, 4 + blob // 80), cy + rng.randint(-3, 3)
            if 0 <= x < w and 0 <= y < h:
                grid[y][x] = rng.choice((0, 255))
        return [[max(0, min(255, v)) for v in row] for row in grid]

    def test_normal_print_is_quiet_and_spaghetti_warns(self):
        import random
        import failwatch
        rng = random.Random(4)
        w = failwatch.Watcher()
        w.reset("j1")
        for i in range(14):  # a normal print: the bed and the head move between photos
            r = w.add(self.scene(rng, dx=rng.randint(-6, 6), head=(rng.randint(5, 50), 0)))
            self.assertFalse(r["suspect"], (i, r))
        results = [w.add(self.scene(rng, dx=rng.randint(-6, 6), blob=n)) for n in (250, 400, 550, 700)]
        self.assertTrue(any(r["suspect"] for r in results), results)
        self.assertEqual(sum(r["suspect"] for r in results), 1)  # one notice, not one per photo
        w.ignore()
        self.assertGreater(w.relax, 1)

    def test_the_room_beside_the_bed_is_not_watched(self):
        import random
        import failwatch
        rng = random.Random(4)
        w = failwatch.Watcher()
        w.reset("j1")
        top = int(failwatch.REGION[1] * failwatch.GRID_H)
        rows = int(failwatch.REGION[3] * failwatch.GRID_H) - top
        first = failwatch.watched_from(rows, int(failwatch.REGION[2] * failwatch.GRID_W))
        self.assertGreater(first[0], first[-1])  # slanted, like the bed's edge
        for i in range(14):
            grid = self.scene(rng, dx=rng.randint(-2, 2))
            if i >= 8:  # a tall piece: the camera has climbed and shows the table and someone beside the bed
                for y in range(rows):
                    for x in range(first[y]):
                        grid[top + y][x] = 255 if (x // 3 + i // 4) % 2 else 0
            r = w.add(grid)
            self.assertEqual(r["reasons"], [], (i, r))

    def test_a_big_pale_print_carried_by_the_bed_is_not_a_moved_piece(self):
        import random
        import failwatch
        rng = random.Random(4)
        w = failwatch.Watcher()
        w.reset("j1")

        def frame(x0, piece=True):  # a dark plate with a wide pale print on it, its left edge at x0
            return [[(215 if piece and 10 <= y < 16 and x0 + 3 <= x < x0 + 31 else 35) + rng.randint(-4, 4)
                     if 9 <= y < 20 and x0 <= x < x0 + 34 else 110 + y + rng.randint(-4, 4)
                     for x in range(failwatch.GRID_W)] for y in range(failwatch.GRID_H)]
        # the bed stops for several photos in places further apart than the alignment reaches
        for i, x0 in enumerate([16, 16, 16, 34, 17, 16, 16, 34, 35, 35, 34, 34]):
            r = w.add(frame(x0))
            self.assertFalse(r["suspect"], (i, r))
        tangled, threads = [], []
        for _ in range(3):  # and a tangle growing on that same print still warns
            threads += [(round(rng.gauss(42, 3)), round(rng.gauss(13, 1.5)), rng.choice((0, 255))) for _ in range(80)]
            grid = frame(34)
            for x, y, v in threads:
                grid[y][x] = v
            tangled.append(w.add(grid))
        self.assertEqual(sum(r["suspect"] for r in tangled), 1, tangled)

    def test_bright_bed_edge_at_the_border_is_not_spaghetti(self):
        import random
        import failwatch
        rng = random.Random(4)
        w = failwatch.Watcher()
        w.reset("j1")
        edge = int(failwatch.REGION[3] * failwatch.GRID_H) - 1  # the last row of the watched region
        for i in range(12):
            grid = self.scene(rng, dx=rng.randint(-2, 2))
            for x in range(10, 50):  # the dark plate; later the bed's shining metal edge enters the last row
                for y in range(edge - 6, edge):
                    grid[y][x] = 30
                grid[edge][x] = 30 if i < 6 else 225
            r = w.add(grid)
            self.assertNotIn("maraña de hilos", r["reasons"], (i, r))

    def test_gray_format(self):
        import failwatch
        grid = [[(x * y) % 256 for x in range(64)] for y in range(36)]
        self.assertEqual(failwatch.parse_gray(failwatch.format_gray(grid)), grid)
        self.assertEqual(failwatch.parse_gray("64x36:nope"), [])
        self.assertEqual(failwatch.parse_gray("3x3:AAAA"), [])

    def test_server_notice_buttons_and_answer(self):
        import random
        import k4server
        with tempfile.TemporaryDirectory() as d:
            cfg = k4server.normalize_config({"recipes": [{"name": "r"}], "orca_path": os.path.join(d, "o.exe"),
                                             "fail_watch": True, "public_url": "https://pc.ts.net"},
                                            os.path.join(d, "trabajo"))
            jobs = k4server.Jobs(cfg)
            paused = []
            jobs.control = lambda a: paused.append(a) or {"ok": True}
            sent = []
            try:
                rng = random.Random(1)
                with unittest.mock.patch.object(k4server, "notify", lambda c, t, p="", camera=False, actions=None, page="":
                                                sent.append((t, actions))):
                    for i in range(8):
                        jobs._last_gray = FailWatchTest.scene(self, rng, dx=rng.randint(-6, 6))
                        jobs.watch_frame(("j9", "gato"))
                    self.assertEqual(sent, [])
                    for n in (300, 450, 600):
                        jobs._last_gray = FailWatchTest.scene(self, rng, blob=n)
                        jobs.watch_frame(("j9", "gato"))
                self.assertEqual(len(sent), 1)
                self.assertIn("🍝", sent[0][0])
                labels = [a[0] for a in sent[0][1]]
                self.assertEqual(labels, ["⏸️ Pausar", "Ignorar"])
                token = jobs.fail_alert["token"]
                self.assertTrue(sent[0][1][0][1].startswith("https://pc.ts.net/api/failwatch?t=" + token))
                self.assertTrue(jobs.fail_token_ok(token))
                self.assertFalse(jobs.fail_token_ok("otro"))
                self.assertNotIn("token", jobs.fail_state())
                jobs.fail_answer("pause")
                self.assertEqual(paused, ["pause"])  # pause, never stop
                self.assertIsNone(jobs.fail_alert)
                log = os.path.join(cfg["work_dir"], "fotos", "j9", "vigilancia.jsonl")
                with open(log, encoding="utf-8") as f:
                    self.assertEqual(len(f.read().splitlines()), 11)
                req = k4server.ntfy_request({"ntfy_topic": "t", "public_url": "https://pc.ts.net"}, "x",
                                            actions=sent[0][1])
                self.assertIn("http%2C+%E2%8F%B8", req.full_url)
            finally:
                jobs.close()


class ModelLinks(unittest.TestCase):
    def test_sites(self):
        import model_links as ml
        self.assertEqual(ml.site_of("https://www.printables.com/model/36763-gato/files"), ("printables", "36763"))
        self.assertEqual(ml.site_of("https://www.thingiverse.com/thing:763622"), ("thingiverse", "763622"))
        self.assertEqual(ml.site_of("https://makerworld.com/es/models/12345"), ("makerworld", "12345"))
        self.assertIsNone(ml.site_of("https://example.com/a.stl"))
        with self.assertRaisesRegex(ml.LinkError, "Compartir"):
            ml.resolve("https://makerworld.com/es/models/12345", (".stl",))
        with self.assertRaisesRegex(ml.LinkError, "clave de app"):
            ml.resolve("https://www.thingiverse.com/thing:1", (".stl",))

    def test_makerworld_opens_the_browser_and_files_open_with_the_app(self):
        import re
        import k4server
        self.assertIn("mwCheck()", k4server.PAGE)
        self.assertIn('id="mwa"', k4server.PAGE)
        app = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "kobra4_android", "app", "src", "main")
        if not os.path.isdir(app):
            self.skipTest("sin la app de Android")
        import xml.etree.ElementTree as ET
        ns = "{http://schemas.android.com/apk/res/android}"
        filters = [f for a in ET.parse(os.path.join(app, "AndroidManifest.xml")).iter("activity")
                   if a.get(ns + "name") == ".ShareActivity" for f in a.iter("intent-filter")]
        view = [f for f in filters if f.find("action").get(ns + "name") == "android.intent.action.VIEW"]
        self.assertEqual((len(filters), len(view)), (2, 1))
        types = {d.get(ns + "mimeType") for d in view[0].iter("data")}
        self.assertTrue({"model/*", "application/octet-stream", "application/vnd.ms-pki.stl"} <= types)
        self.assertNotIn("*/*", types)  # not offered for photos or PDFs
        with open(os.path.join(app, "java", "com", "chema6785", "kobra4", "ShareActivity.java"), encoding="utf-8") as f:
            exts = re.search(r"\(([a-z0-9|]+)\)\$", f.read()).group(1).split("|")
        self.assertEqual({"." + e for e in exts}, set(k4server.UPLOAD_EXTENSIONS))

    def test_printables_api(self):
        import model_links as ml
        calls = []

        def opener(req):
            q = json.loads(req.data)
            calls.append(q)
            if "ModelFiles" in q["query"]:
                return {"data": {"print": {"id": "5", "name": "Gato", "stls": [
                    {"id": "1", "name": "gato.stl"}, {"id": "2", "name": "base.3mf"}, {"id": "3", "name": "leeme.pdf"}]}}}
            return {"data": {"getDownloadLink": {"ok": True, "output": {"link": f"https://files/{q['variables']['id']}"}}}}
        name, files, _ = ml.resolve("https://www.printables.com/model/5-gato", (".stl", ".3mf"), opener=opener)
        self.assertEqual((name, files), ("Gato", [("gato.stl", "https://files/1"), ("base.3mf", "https://files/2")]))
        self.assertEqual(calls[1]["variables"], {"id": "1", "modelId": "5", "fileType": "stl", "source": "model_detail"})

        def blocked(req):
            raise ml.LinkError("La web no deja descargar desde el PC ahora mismo (403). " + ml.PHONE_HINT)
        with self.assertRaisesRegex(ml.LinkError, "Compartir"):
            ml.resolve("https://www.printables.com/model/5", (".stl",), opener=blocked)

    def test_download_several_files_makes_a_zip(self):
        import threading
        import zipfile
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        import k4server

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                body = f"solid {self.path}\n".encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        try:
            with tempfile.TemporaryDirectory() as d:
                two = lambda url, exts, token: ("Gato: v2", [("gato.stl", base + "/a"), ("../base.stl", base + "/b")], {})
                path = k4server.download("https://www.printables.com/model/5", d, resolver=two)
                self.assertTrue(path.endswith("Gato_ v2.zip"))
                with zipfile.ZipFile(path) as z:
                    self.assertEqual(sorted(z.namelist()), ["base.stl", "gato.stl"])
                one = lambda url, exts, token: ("Gato", [("gato.stl", base + "/a")], {})
                path = k4server.download("https://www.printables.com/model/5", d, resolver=one)
                self.assertEqual(os.path.basename(path), "gato.stl")
                path = k4server.download(base + "/c.stl", d, resolver=lambda *a: None)
                self.assertEqual(open(path).read(), "solid /c.stl\n")
        finally:
            srv.shutdown()
            srv.server_close()

class UpstreamWatch(unittest.TestCase):
    def test_report_only_what_changed(self):
        import upstream_watch as u
        pages = {"/repos/OrcaSlicer/OrcaSlicer/releases?per_page=15": [
                     {"tag_name": "nightly-builds", "prerelease": True, "published_at": "2024-01-01T00:00:00Z",
                      "assets": [{"updated_at": "2026-12-08T03:00:00Z"}]},
                     {"tag_name": "v2.6.0-beta", "prerelease": True}, {"tag_name": "v2.5.3", "published_at": "2026-11-28T1"}],
                 "/repos/JeyciHouses1986/OrcaSlicer-Kobra4/commits?per_page=10": [
                     {"sha": "bbbbbbbbb", "commit": {"message": "Fix purge\n\nmore"}},
                     {"sha": "aaaaaaaaa", "commit": {"message": "Old"}}],
                 "/repos/JeyciHouses1986/OrcaSlicer-Kobra4/releases?per_page=5": [{"tag_name": "v2.6.0-k4.1"}],
                 "/repos/OrcaSlicer/OrcaSlicer/pulls/17532": {"state": "open", "title": "Kobra 4", "updated_at": "2026-12-01T0"}}
        state = u.collect(lambda path: pages.get(path, [] if "commits?sha" in path else None))
        self.assertEqual((state["orca_release"], state["orca_nightly"], state["jeyci_head"]), ("v2.5.3", "2026-12-08", "bbbbbbb"))
        old = dict(state, jeyci_head="aaaaaaa", pr_state="open")
        lines, changed = u.report(old, state)
        self.assertTrue(changed)
        self.assertEqual(lines[1], "  - `bbbbbbb Fix purge`")  # only the new commit
        self.assertEqual(u.report(state, state), ([], False))
        self.assertEqual(u.state_of(u.body_for(state)), state)

    def test_ha_report_checks_ha_without_spoolman(self):
        import k4server
        sent = []
        def no_spoolman(self, *a, **k):
            raise homeassist.HAError("sin Spoolman")
        with unittest.mock.patch.object(homeassist.HomeAssistant, "set_state",
                                        lambda self, *a, **k: sent.append(a[0])), \
                unittest.mock.patch.object(homeassist.HomeAssistant, "spoolman", no_spoolman):
            report = k4server.ha_report({"ha_url": "https://x.ui.nabu.casa", "ha_token": "t"})
        self.assertEqual(sent, ["sensor.kobra4_prueba"])
        self.assertEqual(report[0], "Home Assistant: token correcto ✔")

    def test_issues_off_keeps_state_in_file(self):
        import io, tempfile, urllib.error, contextlib
        import upstream_watch as u
        calls = []
        def gh(path, token="", method="GET", body=None):
            calls.append((method, path))
            if "/issues" in path and method == "POST":  # as GitHub: listing answers [], creating 410
                raise urllib.error.HTTPError(path, 410, "Gone", {}, None)
            return []
        state = {"orca_release": "v2.5.5", "orca_release_date": "", "orca_nightly": "", "orca_week_commits": 0,
                 "jeyci_head": "", "jeyci_new": [], "jeyci_release": "", "pr_state": "open", "pr_title": "", "pr_updated": ""}
        with tempfile.TemporaryDirectory() as d, unittest.mock.patch.object(u, "gh", gh), \
                unittest.mock.patch.object(u, "collect", lambda get: state), \
                unittest.mock.patch.dict(os.environ, {"STATE_FILE": os.path.join(d, "s", "state.json"), "NTFY_TOPIC": "",
                                             "GITHUB_STEP_SUMMARY": ""}):
            for expected in ("OrcaSlicer v2.5.5", "Sin novedades"):  # second run: same state, nothing new
                out = io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                    u.main()
                self.assertIn(expected, out.getvalue())
        self.assertEqual([m for m, _ in calls], ["GET", "POST"] * 2)  # no comment on a missing issue

class AceWatchTest(unittest.TestCase):
    """v29: humidity warnings per ACE unit and Spoolman spools linked on their own when loaded."""

    @staticmethod
    def status(humidity=50, slots=(("PLA", "#FF0000"), ("PETG", "#000000"), None, None), drying=False):
        return {"online": True, "ace": [{"index": 0, "humidity": humidity, "drying": drying}],
                "slots": [{"slot": i + 1, "loaded": s is not None, "type": s[0] if s else "", "color": s[1] if s else "#000000"}
                          for i, s in enumerate(slots)]}

    def test_humidity_warns_for_the_most_delicate_material_loaded(self):
        import ace_watch
        w = ace_watch.humidity_warnings(self.status(40))
        self.assertEqual([(x["unit"], x["material"], x["temp"]) for x in w], [(0, "PETG", 55)])
        self.assertIn("ACE 1 al 40 %", w[0]["text"])
        self.assertEqual(ace_watch.humidity_warnings(self.status(40), {1}), [])  # the print only uses the PLA
        self.assertEqual(len(ace_watch.humidity_warnings(self.status(50), {1})), 1)
        self.assertEqual(ace_watch.humidity_warnings(self.status(30)), [])
        self.assertEqual(ace_watch.humidity_warnings(self.status(60, drying=True)), [])
        self.assertEqual(ace_watch.humidity_warnings(self.status(-1)), [])

    def test_loaded_spool_links_to_the_only_one_that_fits(self):
        import ace_watch
        spools = [{"id": 7, "name": "Anycubic PLA Rojo", "material": "PLA", "color": "#FE0101", "left": 800},
                  {"id": 8, "name": "Anycubic PETG Negro", "material": "PETG", "color": "#000000", "left": 900},
                  {"id": 9, "name": "Anycubic PETG Negro", "material": "PETG", "color": "#050505", "left": 300}]
        st = self.status()
        out = ace_watch.auto_links(st, {}, {}, spools)
        self.assertEqual(out[0][:2], ("1", 7))
        self.assertEqual(out[1][:2], ("2", None))  # two black PETG: ask, link nothing
        self.assertIn("2 bobinas", out[1][2])
        seen = ace_watch.slot_states(st)
        self.assertEqual(ace_watch.auto_links(st, seen, {"1": 7}, spools), [])  # nothing changed
        emptied = self.status(slots=(None, ("PETG", "#000000"), None, None))
        self.assertEqual(ace_watch.auto_links(emptied, seen, {"1": 7}, spools), [("1", 0, "")])
        # spool 8 is in slot 3 already: slot 2's black PETG can only be 9
        moved = self.status(slots=(("PLA", "#FF0000"), ("PETG", "#000000"), ("PETG", "#000000"), None))
        out = ace_watch.auto_links(moved, ace_watch.slot_states(self.status(slots=(("PLA", "#FF0000"), None, ("PETG", "#000000"), None))),
                                   {"1": 7, "3": 8}, spools)
        self.assertEqual(out[0][:2], ("2", 9))
        # a different colour in a linked slot unlinks it
        other = self.status(slots=(("PLA", "#0000FF"), None, None, None))
        self.assertEqual(ace_watch.auto_links(other, seen, {"1": 7}, spools), [("1", 0, "")])
        # a used-up spool still in Spoolman does not get in the way of the new one, nor is it unlinked while it is loaded
        new = [dict(spools[0], left=0), dict(spools[0], id=17, left=1000)]
        self.assertEqual([o[:2] for o in ace_watch.auto_links(st, ace_watch.slot_states(emptied), {}, new)], [("1", 17)])
        self.assertEqual(ace_watch.auto_links(st, seen, {"1": 7}, new), [])
        self.assertEqual([o[:2] for o in ace_watch.auto_links(st, {}, {}, new[:1])], [("1", 7)])
        # its spool is no longer in Spoolman: the unchanged slot moves to the one that fits, or stays unlinked
        self.assertEqual([o[:2] for o in ace_watch.auto_links(st, seen, {"1": 15}, spools)], [("1", 7)])
        self.assertEqual(ace_watch.auto_links(st, seen, {"1": 15}, spools[1:]), [("1", 0, "")])
        # the slot was seen before its spool was in Spoolman: once it is, the unchanged slot gets linked
        self.assertEqual(ace_watch.auto_links(st, seen, {}, []), [])
        out = ace_watch.auto_links(st, seen, {}, spools)
        self.assertEqual([o[:2] for o in out], [("1", 7)])  # slot 2 (two fit) stays quiet: no notice every minute

    def test_print_cost_needs_every_filament_priced(self):
        jobs = unittest.mock.MagicMock()
        jobs.library.prices.return_value = {"PLA": 20.0}
        slots = [{"slot": 1, "type": "PLA"}, {"slot": 2, "type": "PETG"}]
        import k4server
        cost = k4server.Jobs.print_cost
        self.assertEqual(cost(jobs, [85.0], [{"paint_index": 0, "ams_index": 0}], slots), "1,70 €")
        self.assertIsNone(cost(jobs, [85.0, 10.0], [{"paint_index": 0, "ams_index": 0}, {"paint_index": 1, "ams_index": 1}], slots))
        self.assertIsNone(cost(jobs, [85.0], [], slots))


# Throwaway certificates for the fake Dafang below (used nowhere else): self-signed, like the real camera's
FAKE_CAMERA = """-----BEGIN PRIVATE KEY-----
MIGHAgEAMBMGByqGSM49AgEGCCqGSM49AwEHBG0wawIBAQQgDzt7cRFkbBN8CBdc
h6mf5vq5VEHtFjOYX6W68ef3PdehRANCAAQmNxBUL75ujENpUuzLTTPxqr23vjfp
eNamRCZ7FM94INvrB5cTErtVfFKQmqZ6r7CEcWQ+eXSjHPGvpieVbjpR
-----END PRIVATE KEY-----
-----BEGIN CERTIFICATE-----
MIIBhDCCASmgAwIBAgIUcKp3neRoinqd6t6/s+7iflU5Gu8wCgYIKoZIzj0EAwIw
FjEUMBIGA1UEAwwLZGFmYW5nLXRlc3QwIBcNMjYxMjMxMTQwNzU3WhgPMjEyNjEy
MDcxNDA3NTdaMBYxFDASBgNVBAMMC2RhZmFuZy10ZXN0MFkwEwYHKoZIzj0CAQYI
KoZIzj0DAQcDQgAEJjcQVC++boxDaVLsy00z8aq9t7436XjWpkQmexTPeCDb6weX
ExK7VXxSkJqmeq+whHFkPnl0oxzxr6YnlW46UaNTMFEwHQYDVR0OBBYEFAZT7U0Z
angc+yje/g3cV0isq1y1MB8GA1UdIwQYMBaAFAZT7U0Zangc+yje/g3cV0isq1y1
MA8GA1UdEwEB/wQFMAMBAf8wCgYIKoZIzj0EAwIDSQAwRgIhAOS55x8rVSXK6eKl
Ql8y0RwnLg8dU2wMcvkcCKo5LkDkAiEAhQ0y4KD27KFh6LSiMWyFtLbnhR4HVWdz
HqOSEOtI3PU=
-----END CERTIFICATE-----
"""
OTHER_CAMERA = """-----BEGIN PRIVATE KEY-----
MIGHAgEAMBMGByqGSM49AgEGCCqGSM49AwEHBG0wawIBAQQgbXehXgV3UUmcv3lL
3/NHv2blBIZp6iRZqVRA/wN71EehRANCAASfHrnb71+g/2qtC9Fk6HShG4rrA2Kj
LkJybZ6KykIomf5HZfZdQ2A3LLIXJ9ii3ZryX+qe2KjEMDrkl961s++m
-----END PRIVATE KEY-----
-----BEGIN CERTIFICATE-----
MIIBhTCCASugAwIBAgIUEprbkdns1bjSilCOWF79H5Kc9+swCgYIKoZIzj0EAwIw
FzEVMBMGA1UEAwwMZGFmYW5nLW90aGVyMCAXDTI2MTIzMTE0MDc1N1oYDzIxMjYx
MjA3MTQwNzU3WjAXMRUwEwYDVQQDDAxkYWZhbmctb3RoZXIwWTATBgcqhkjOPQIB
BggqhkjOPQMBBwNCAASfHrnb71+g/2qtC9Fk6HShG4rrA2KjLkJybZ6KykIomf5H
ZfZdQ2A3LLIXJ9ii3ZryX+qe2KjEMDrkl961s++mo1MwUTAdBgNVHQ4EFgQUIk0H
EJRkFy9rF34kpxnvMqO51ZIwHwYDVR0jBBgwFoAUIk0HEJRkFy9rF34kpxnvMqO5
1ZIwDwYDVR0TAQH/BAUwAwEB/zAKBggqhkjOPQQDAgNIADBFAiBd8Pux+QDUgjkR
JcW4Gz760VwAmMM0tCnh6CwOi0HbXgIhAPtnQvNCNnGqUX6ngpEd4UmPchSjbcei
REE0Vgqdn+i9
-----END CERTIFICATE-----
"""


class LocalCameraTest(unittest.TestCase):
    """local_camera.py against a fake Dafang: HTTPS, self-signed, basic authentication."""
    PASSWORD = "clave-ñ-secreta-93"
    PHOTO = b"\xff\xd8\xff\xe0 foto de prueba"

    def setUp(self):
        import base64
        import http.server
        import ssl
        import local_camera
        self.lc = local_camera
        self.dir = tempfile.TemporaryDirectory()
        self.seen, self.mode = [], "ok"
        test = self
        login = "Basic " + base64.b64encode(f"root:{self.PASSWORD}".encode()).decode()

        class Dafang(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                test.seen.append((self.path, self.headers.get("Authorization")))
                body, status = test.PHOTO, 200
                if self.headers.get("Authorization") != login:
                    status, body = 401, b"no"
                elif test.mode == "html":
                    body = b"<html>"
                elif test.mode == "redirect":
                    status = 302
                elif test.mode == "slow":
                    time.sleep(1.2)
                elif test.mode == "cut":
                    return self.connection.close()
                try:
                    self.send_response(status)
                    if status == 302:
                        self.send_header("Location", "http://192.168.0.1/")
                    self.end_headers()  # no Content-Length, like a CGI
                    self.wfile.write(body)
                except OSError:
                    pass

        def serve(pem):
            path = os.path.join(self.dir.name, "c.pem")
            with open(path, "w") as f:
                f.write(pem)
            server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Dafang)
            server.handle_error = lambda *a: None
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(path)
            server.socket = context.wrap_socket(server.socket, server_side=True)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(lambda: (server.shutdown(), server.server_close()))
            return server.server_address[1]

        self.serve = serve
        patches = [unittest.mock.patch.object(local_camera, "PORT", serve(FAKE_CAMERA))]
        if sys.platform != "win32":  # DPAPI is Windows'
            patches += [unittest.mock.patch.object(local_camera, "_dpapi", lambda name, data: data[::-1])]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.dir.cleanup)

    def set_up(self, old=None, password=None, **k):
        return self.lc.set_up(old or {}, "127.0.0.1", "root", self.PASSWORD if password is None else password, **k)

    def error(self, call, *a, kind=None):
        with self.assertRaises(kind or self.lc.CameraError) as got:
            call(*a)
        self.assertNotIn(self.PASSWORD, str(got.exception) + repr(got.exception))
        return str(got.exception)

    def test_set_up_saves_the_password_encrypted(self):
        settings = self.set_up()
        self.assertNotIn(self.PASSWORD, json.dumps(settings, ensure_ascii=False))
        self.assertEqual(self.lc.unprotect(settings["secret"]), self.PASSWORD)
        self.assertFalse(settings["notify"])  # off by default
        self.assertEqual(self.lc.photo_with(settings), self.PHOTO)
        self.assertEqual(self.set_up(settings, "")["secret"], settings["secret"])  # empty: the saved one
        self.error(self.set_up, None, "")
        self.assertIn("contraseña", self.error(self.lc.set_up, dict(settings, ip="192.168.0.9"), "127.0.0.1", "root", ""))
        self.assertIn("usuario o la contraseña", self.error(self.set_up, None, "otra"))
        self.assertIn("programa", self.error(self.lc.unprotect, "no es base64"))

    def test_only_private_addresses(self):
        for bad in ("", "8.8.8.8", "camara.example.com", "192.168.0.55/x", "0.0.0.0", "https://192.168.0.55", "::1"):
            self.error(self.lc.clean_ip, bad)
        self.assertEqual(self.lc.clean_ip(" 192.168.0.55 "), "192.168.0.55")

    def test_another_certificate_never_gets_the_password(self):
        settings = self.set_up()
        self.seen.clear()
        with unittest.mock.patch.object(self.lc, "PORT", self.serve(OTHER_CAMERA)):
            self.error(self.lc.photo_with, settings, kind=self.lc.CertificateChanged)
            self.error(self.set_up, settings, "", kind=self.lc.CertificateChanged)
            self.assertEqual(self.seen, [])
            accepted = self.set_up(settings, "", accept_certificate=True)
            self.assertNotEqual(accepted["cert"], settings["cert"])
        self.error(self.lc.photo_with, dict(settings, cert=""))

    def test_the_rest_of_the_program_still_checks_certificates(self):
        import urllib.request
        self.set_up()
        with self.assertRaisesRegex(Exception, "CERTIFICATE_VERIFY_FAILED"):
            urllib.request.urlopen(f"https://127.0.0.1:{self.lc.PORT}/", timeout=5)

    def test_commands_are_a_closed_list(self):
        camera = self.lc.LocalCamera({"local_camera": self.set_up()})
        self.seen.clear()
        for bad in ("reboot", "motor_left", "left&cmd=reboot", "", None, ["left"], {}):
            self.error(camera.command, bad)
        self.assertEqual(self.seen, [])
        for name in self.lc.COMMANDS:
            camera.command(name)
        self.assertEqual([p for p, _ in self.seen], ["/cgi-bin/action.cgi?cmd=" + c for c in (
            "motor_left", "motor_right", "motor_up", "motor_down", "night_mode_on", "night_mode_off")])

    def test_errors_are_clear(self):
        settings = self.set_up()
        for mode, text in (("html", "no ha mandado una foto"), ("redirect", "302"), ("cut", "cortado")):
            self.mode = mode
            self.seen.clear()
            self.assertIn(text, self.error(self.lc.photo_with, settings))
            self.assertEqual(len(self.seen), 1)  # no redirect followed, nothing repeated
        self.mode = "slow"
        with unittest.mock.patch.object(self.lc, "TIMEOUT", 0.4):
            self.assertIn("tarda demasiado", self.error(self.lc.photo_with, settings))
        with unittest.mock.patch.object(self.lc, "PORT", 1), unittest.mock.patch.object(self.lc, "TIMEOUT", 0.4):
            self.error(self.lc.photo_with, settings)

    def test_notices_show_only_the_marked_part(self):
        import io
        import k4server
        cfg = k4server.normalize_config({"recipes": [{"name": "r"}], "orca_path": os.path.join(self.dir.name, "o.exe")},
                                        os.path.join(self.dir.name, "trabajo"))
        cfg["local_camera"] = settings = dict(self.set_up(), photos=True)
        os.makedirs(cfg["work_dir"], exist_ok=True)
        jobs = k4server.Jobs(cfg)
        self.addCleanup(jobs.close)
        camera = jobs.local_camera
        self.assertEqual(camera.view, {})
        for bad in (0, [], [0, 0, 1], [0.5, 0, 0.55, 1], [0.9, 0, 0.1, 1], [0, 0, 2, 1], ["0", 0, 1, 1], [0, 0, True, 1],
                    [0, 0, float("nan"), 1]):
            self.assertRaises(self.lc.CameraError, camera.set_view, bad)
        camera.set_view([0.25, 0.5, 1, 1])
        self.assertEqual(camera.view, {"view": [0.25, 0.5, 1.0, 1.0], "moved": False})
        jobs.photo_from = "/localcam"
        with open(jobs.photo_path(), "wb") as f:
            f.write(b"\xff\xd8\xff broken")
        self.assertEqual(jobs.notice_photo(jobs.photo_path()), jobs.photo_path())  # a photo that cannot be cut: whole
        self.assertEqual(jobs.notice_photo(""), "")
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("sin Pillow")
        img = Image.new("RGB", (400, 200), "red")
        img.paste("blue", (100, 100, 400, 200))
        data = io.BytesIO()
        img.save(data, "JPEG")
        self.PHOTO = data.getvalue()

        def told(picture):
            with Image.open(picture) as i:
                return i.size, [max(range(3), key=p.__getitem__) for p in (i.getpixel((5, 5)), i.getpixel((i.width - 5, 5)))]
        sent = []
        with unittest.mock.patch.object(k4server, "notify", lambda c, text, picture="", **k: sent.append(told(picture))), \
                unittest.mock.patch.object(jobs, "camera_snapshot", lambda *a, **k: ""):
            jobs._watch_job({"id": "5", "name": "gato", "status": 2}, ("5", 1))
            jobs.first_layer_notice({"id": "5", "name": "gato"})
            jobs.local_camera_notice("gato")
            self.assertEqual(sent, [((300, 100), [2, 2])] * 3)
            self.assertEqual(told(jobs.photo_path())[0], (400, 200))  # the album and the page keep the whole photo
            # with the printer's camera, never
            jobs.photo_from = "/camera"
            self.assertEqual(jobs.notice_photo(jobs.photo_path()), jobs.photo_path())
            jobs.photo_from = "/localcam"
            # the night vision does not move it; an arrow does, and then it is the whole photo until it is marked again
            self.assertFalse(camera.command("night_on")["moved"])
            self.assertTrue(camera.command("left")["moved"])
            self.assertTrue(camera.view["moved"])
            self.assertEqual(jobs.notice_photo(jobs.photo_path()), jobs.photo_path())
            camera.set_view([0.25, 0.5, 1, 1])
            self.assertNotEqual(jobs.notice_photo(jobs.photo_path()), jobs.photo_path())
        cfg["local_camera"] = dict(settings, ip="192.168.0.99")  # another camera
        self.assertEqual(camera.view, {})
        cfg["local_camera"] = settings
        camera.set_view(None)
        self.assertEqual(camera.view, {})

    def test_photos_of_the_print_from_the_local_camera(self):
        import k4server
        cfg = k4server.normalize_config({"recipes": [{"name": "r"}], "orca_path": os.path.join(self.dir.name, "o.exe")},
                                        os.path.join(self.dir.name, "trabajo"))
        cfg["local_camera"] = settings = dict(self.set_up(), photos=True)
        self.assertTrue(self.set_up(settings, "")["photos"])  # kept when the camera is set up again
        os.makedirs(cfg["work_dir"], exist_ok=True)
        jobs = k4server.Jobs(cfg)
        self.addCleanup(jobs.close)
        printer, printer_photo = [], b"\xff\xd8\xff printer"

        def snapshot(album=None, watch_only=False):  # the printer's camera
            printer.append(watch_only)
            if watch_only:
                return jobs.watch_path()
            with open(jobs.photo_path(), "wb") as f:
                f.write(printer_photo)
            return jobs.photo_path()

        def last():
            with open(jobs.photo_path(), "rb") as f:
                return f.read()

        with open(jobs.near_path(), "wb") as f:
            f.write(b"old")
        logs = []
        k4server.LOG_HOOKS.append(logs.append)
        self.addCleanup(k4server.LOG_HOOKS.remove, logs.append)
        with unittest.mock.patch.object(jobs, "camera_snapshot", snapshot):
            self.assertEqual(jobs.take_photo(("5", "gato"), True), jobs.photo_path())
            self.assertEqual((last(), printer), (self.PHOTO, []))
            self.assertFalse(os.path.exists(jobs.near_path()))
            self.assertTrue(jobs.photo())
            self.assertEqual([len(a["photos"]) for a in jobs.albums()], [1])
            self.assertEqual((jobs.photo_from, k4server.camera_page(cfg)), ("/localcam", "/localcam"))  # what a tap opens
            url = k4server.ntfy_request(dict(cfg, ntfy_topic="t", public_url="https://pc.ts.net"), "x", camera=True).full_url
            self.assertIn("pc.ts.net%2Flocalcam", url)
            self.assertNotIn("pc.ts.net%2Fcamera", url)
            cfg["fail_watch"] = True  # still judged with the printer's camera, without touching the photo
            jobs.take_photo(("5", "gato"), True)
            self.assertEqual((last(), printer), (self.PHOTO, [True]))
            told = []
            with unittest.mock.patch.object(k4server, "notify", lambda c, text, picture="", **k: told.append((picture, k.get("page")))):
                jobs.first_layer_notice({"id": "5", "name": "gato"})
                self.assertEqual(told[0][0], jobs.photo_path())
                self.assertRegex(told[0][1], r"^/\?foto=5/\d+$")  # no close-up of the printer's camera
                cfg["local_camera"] = dict(settings, notify=True)
                jobs._watch_job({"id": "5", "name": "gato", "status": 2}, ("5", 1))
                time.sleep(0.3)
                self.assertEqual(len(told), 2)  # its photo is already in the notice: no second one
            self.assertEqual(printer, [True])
            self.mode, jobs.local_camera._time = "cut", 0.0
            jobs.take_photo(("5", "gato"), True)
            jobs.take_photo(("5", "gato"), True)
            self.assertEqual((last(), printer), (printer_photo, [True, False, False]))
            self.assertEqual(sum("cámara de la impresora" in line for line in logs), 1)
            self.mode, cfg["local_camera"] = "ok", dict(settings, photos=False)
            jobs.take_photo(("5", "gato"))
            self.assertEqual(printer[-1], False)
        with open(jobs.photo_path(), "wb") as f:
            f.write(self.PHOTO)
        jobs.save_frame(b"data:image/jpeg;base64,/9j/")  # the printer's camera again
        self.assertEqual((jobs.photo_from, k4server.camera_page(cfg)), ("/camera", "/camera"))
        self.assertEqual(k4server.add_event("x", camera_at="/localcam")["camera_page"], "/localcam")
        with open(jobs.photo_path(), "wb") as f:
            f.write(self.PHOTO)
        jobs._watch_only, when = True, getattr(jobs, "photo_time", 0)
        import base64
        jobs.save_frame(b"data:image/jpeg;base64," + base64.b64encode(printer_photo))
        self.assertEqual((last(), jobs.photo_time), (self.PHOTO, when))
        with open(jobs.watch_path(), "rb") as f:
            self.assertEqual(f.read(), printer_photo)

    def test_server_page_and_notice(self):
        import urllib.error
        import urllib.request
        import k4server
        cfg = k4server.normalize_config({"recipes": [{"name": "r"}], "orca_path": os.path.join(self.dir.name, "o.exe"),
                                         "web": {"password": "pagina"}}, os.path.join(self.dir.name, "trabajo"))
        jobs = k4server.Jobs(cfg)
        self.addCleanup(jobs.close)
        server = k4server._Server(("127.0.0.1", 0), k4server.make_handler(cfg, jobs))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(lambda: (server.shutdown(), server.server_close()))
        cookie = {"Cookie": f"{k4server.COOKIE}={k4server.auth_cookie_value('pagina')}"}

        def ask(path, body=None, headers=cookie):
            req = urllib.request.Request(f"http://127.0.0.1:{server.server_address[1]}{path}", data=body, headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=10) as r:
                    return r.status, r.read()
            except urllib.error.HTTPError as e:
                return e.code, e.read()

        logs = []
        k4server.LOG_HOOKS.append(logs.append)
        self.addCleanup(k4server.LOG_HOOKS.remove, logs.append)
        self.assertNotIn("📹 Cámara local".encode(), ask("/")[1])  # not configured: no button
        self.assertIn("no está configurada", ask("/api/localcam/photo.jpg")[1].decode())
        cfg["local_camera"] = settings = self.set_up()  # the window changes it with the server running
        page = ask("/")[1]
        self.assertIn("📹 Cámara local".encode(), page)
        self.assertEqual(ask("/api/localcam/photo.jpg"), (200, self.PHOTO))
        self.assertEqual(ask("/api/localcam/cmd", b'{"cmd": "left"}')[0], 200)
        self.assertEqual(ask("/api/localcam/cmd", b'{"cmd": "reboot"}')[0], 400)
        self.assertEqual(ask("/api/localcam/cmd", b'["left"]')[0], 400)
        for path, body in (("/api/localcam/photo.jpg", None), ("/api/localcam/cmd", b'{"cmd": "left"}')):
            self.assertEqual(ask(path, body, {})[0], 401)  # the page's password
        for text in (page, ask("/localcam")[1], ask("/api/printer")[1]):
            for secret in (self.PASSWORD, settings["secret"], settings["cert"]):
                self.assertNotIn(secret.encode(), text)

        job = {"id": "5", "name": "gato", "status": 2, "layer": 9, "progress": 100}
        jobs.camera_snapshot, jobs.picture_of = lambda album=None: "", lambda name: ""
        told, done = [], threading.Event()

        def notify(c, text, picture="", **k):
            told.append((text, picture, k.get("page")))
            if "Cámara local" in text:
                done.set()

        with unittest.mock.patch.object(k4server, "notify", notify):
            jobs._watch_job(job, ("5", 1))
            self.assertFalse(done.wait(0.3))  # the box is off
            self.assertEqual(len(told), 1)
            cfg["local_camera"] = dict(settings, notify=True)
            jobs._watch_job(job, ("5", 1))
            self.assertTrue(done.wait(10))
            self.assertEqual(told[-1][2], "/localcam")
            with open(told[-1][1], "rb") as f:
                self.assertEqual(f.read(), self.PHOTO)
            self.mode, count = "cut", len(told)
            jobs.local_camera._time = 0.0
            jobs.local_camera_notice("gato")  # the camera fails: no second notice, only a line in the log
            self.assertEqual(len(told), count)
        self.assertTrue(any("sin la foto de la cámara local" in line for line in logs), logs)
        self.assertFalse(any(self.PASSWORD in line for line in logs))


class OtherCameraTest(unittest.TestCase):
    """local_camera.py with any RTSP camera: addresses, and the photo from a fake one that asks for the password."""
    PASSWORD = "cl@ve/ñ #93"
    PHOTO = b"\xff\xd8\xff foto"

    def setUp(self):
        import base64
        import hashlib
        import http.server
        import re
        import local_camera
        self.lc, self.seen, self.offers = local_camera, [], ["Digest", "Basic"]
        test = self
        md5 = lambda t: hashlib.md5(t.encode()).hexdigest()

        class Camera(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                login = self.headers.get("Authorization") or ""
                test.seen.append((self.path, login))
                good = login == "Basic " + base64.b64encode(f"admin:{test.PASSWORD}".encode()).decode()
                if login.startswith("Digest "):
                    f = dict(re.findall(r'(\w+)="?([^",]+)"?', login))
                    good = f["uri"] == self.path and f["response"] == md5(":".join((
                        md5(f"admin:cam:{test.PASSWORD}"), "abc", f["nc"], f["cnonce"], "auth", md5("GET:" + self.path))))
                self.send_response(200 if good or not test.offers else 401)
                if not good:
                    for offer in test.offers:
                        self.send_header("WWW-Authenticate", offer + ' realm="cam"' +
                                         (', nonce="abc", qop="auth"' if offer == "Digest" else ""))
                self.end_headers()
                self.wfile.write(test.PHOTO if good or not test.offers else b"no")

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Camera)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(lambda: (server.shutdown(), server.server_close()))
        self.photo = f"http://127.0.0.1:{server.server_address[1]}/snap.jpg?ch=1"
        if sys.platform != "win32":
            p = unittest.mock.patch.object(local_camera, "_dpapi", lambda name, data: data[::-1])
            p.start()
            self.addCleanup(p.stop)

    def set_up(self, old=None, rtsp="rtsp://127.0.0.1:554/stream1", photo=None, user="admin", password=None):
        return self.lc.set_up_other(old or {}, rtsp, self.photo if photo is None else photo, user,
                                    self.PASSWORD if password is None else password)

    def test_only_addresses_of_the_home_network(self):
        for bad in ("", "exec:calc", "ffmpeg:rtsp://10.0.0.1/", "http://10.0.0.1/", "rtsp://8.8.8.8/x", "rtsp://camara.com/x",
                    "rtsp://10.0.0.1/x#video=h264", "rtsp://10.0.0.1:99999/", "rtsp://10.0.0.1/a b", "rtsp://u:s3creto@/x",
                    "rtsp://u:s3cr/eto@10.0.0.1/", "rtsp://10.0.0.1/a\nb", "rtsp://10.0.0.1/password=•••"):
            with self.assertRaises(self.lc.CameraError) as e:
                self.lc.clean_url(bad, ("rtsp",))
            self.assertNotIn("s3cr", str(e.exception))
        self.assertNotIn("{", self.lc.clean_url("rtsp://10.0.0.1/${PATH}", ("rtsp",)).geturl())  # go2rtc would replace it

    def test_passwords_in_an_address_are_kept_encrypted(self):
        settings = self.set_up(rtsp="rtsp://ana:s3creto@10.0.0.2/user=x&password=s3creto&ch=1.sdp", photo="", user="", password="")
        self.assertNotIn("s3creto", json.dumps(settings))
        self.assertEqual(settings["rtsp"], "rtsp://ana@10.0.0.2/user=x&password=•••&ch=1.sdp")
        self.assertEqual(self.lc.rtsp_source(settings), "rtsp://ana:s3creto@10.0.0.2/user=x&password=s3creto&ch=1.sdp")
        again = self.set_up(settings, rtsp=settings["rtsp"], photo="", user="", password="")  # what the window shows
        self.assertEqual(self.lc.rtsp_source(again), self.lc.rtsp_source(settings))

    def test_the_saved_password_is_only_for_the_same_camera(self):
        import urllib.parse
        settings = self.set_up(photo="")
        self.assertNotIn(self.PASSWORD, json.dumps(settings, ensure_ascii=False))
        self.assertEqual(urllib.parse.unquote(urllib.parse.urlsplit(self.lc.rtsp_source(settings)).password), self.PASSWORD)
        self.assertEqual(self.set_up(settings, rtsp="rtsp://127.0.0.1/other", photo="", password="")["secret"], settings["secret"])
        self.assertNotIn("secret", self.set_up(settings, rtsp="rtsp://10.0.0.9/stream1", photo="", password=""))
        self.assertNotIn("secret", self.set_up(settings, photo="", user="otro", password=""))
        self.assertNotIn("secret", self.set_up({"ip": "127.0.0.1", "user": "admin", "secret": "x"}, photo="", password=""))

    def test_photo(self):
        settings = self.set_up()
        self.assertEqual(self.lc.photo_with(settings), self.PHOTO)
        self.assertEqual(self.seen[0], ("/snap.jpg?ch=1", ""))  # nothing is sent until it is asked for
        self.assertTrue(all(not login or login.startswith("Digest") for _, login in self.seen))  # better than basic
        self.offers = ["Basic"]
        self.assertEqual(self.lc.photo_with(settings), self.PHOTO)
        self.seen.clear()
        with self.assertRaisesRegex(self.lc.CameraError, "usuario o la contraseña"):
            self.set_up(password="otra")
        self.assertEqual(len(self.seen), 2)  # not repeated: some cameras lock the user out
        self.offers = []
        self.assertEqual(self.lc.photo_with(self.set_up(user="", password="")), self.PHOTO)

    def test_what_each_camera_can_do(self):
        import k4server
        video_only = dict(self.set_up(photo=""), photos=True)
        camera = self.lc.LocalCamera({"local_camera": video_only})
        self.assertEqual((camera.ready, camera.takes_photos, camera.moves), (True, False, False))
        self.assertEqual(k4server.camera_page({"local_camera": video_only}), "/camera")
        self.assertRaisesRegex(self.lc.CameraError, "dirección de la foto", camera.photo)
        self.assertRaisesRegex(self.lc.CameraError, "mover", camera.command, "left")
        camera = self.lc.LocalCamera({"local_camera": dict(self.set_up(), photos=True)})
        self.assertTrue(camera.takes_photos)
        self.assertEqual(camera.photo(), self.PHOTO)

    def test_the_photo_of_another_certificate_is_not_asked_for(self):
        import ssl
        import http.server
        with tempfile.TemporaryDirectory() as folder:
            hits = []

            class Secure(http.server.BaseHTTPRequestHandler):
                def log_message(self, *a):
                    pass

                def do_GET(self):
                    hits.append(self.path)
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(OtherCameraTest.PHOTO)

            path = os.path.join(folder, "c.pem")
            with open(path, "w") as f:
                f.write(FAKE_CAMERA)
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(path)
            server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Secure)
            server.socket = context.wrap_socket(server.socket, server_side=True)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(lambda: (server.shutdown(), server.server_close()))
            url = f"https://127.0.0.1:{server.server_address[1]}/s.jpg?pwd=s3creto"
            settings = self.set_up(photo=url)
            self.assertEqual(hits, ["/s.jpg?pwd=s3creto"])
            changed = dict(settings, cert="0" * 64)
            self.assertRaises(self.lc.CertificateChanged, self.lc.photo_with, changed)
            self.assertRaises(self.lc.CertificateChanged, self.set_up, changed, photo=settings["photo"], password="")
            self.assertEqual(len(hits), 1)


FAKE_GO2RTC = """
import base64, http.server, json, os, sys, time
c = json.load(open(sys.argv[2]))
a = c["api"]
login = "Basic " + base64.b64encode((a["username"] + ":" + a["password"]).encode()).decode()
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *x): pass
    def do_GET(self):
        if self.headers.get("Authorization") != login: return self.send_error(401)
        camera = os.environ["KOBRA4_CAMERA"]
        if "wrong" in camera or not camera.startswith("rtsp://127.0.0.1:8554/"):
            self.send_response(500); self.end_headers()
            return self.wfile.write(b"streams: wrong user/pass" if "wrong" in camera else b"streams: dial " + camera.encode())
        assert self.path.endswith("&video=h264,h265")
        self.send_response(200)
        self.send_header("Content-Type", 'video/mp4; codecs="' + ("hvc1.1.6.L93.B0" if "h265" in camera else "avc1.4D401F") + '"')
        self.end_headers()
        try:
            while True:
                self.wfile.write(b"video" * 20); self.wfile.flush(); time.sleep(0.05)
        except OSError: pass
host, port = a["listen"].split(":")
assert c["streams"] == {"camera": "${KOBRA4_CAMERA}"}
assert host == "127.0.0.1" and a["local_auth"] and a["allow_paths"] == ["/api/stream.mp4"]
assert not any(c[k]["listen"] for k in ("rtsp", "webrtc", "srtp")) and "exec" not in c["app"]["modules"]
http.server.ThreadingHTTPServer((host, int(port)), H).serve_forever()
"""


class LiveVideoTest(unittest.TestCase):
    """live_video.py with a fake go2rtc (a Python script in place of the program)."""

    def setUp(self):
        import hashlib
        import io
        import zipfile
        import live_video
        self.lv = live_video
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.work = os.path.join(self.dir.name, "trabajo")
        self.folder = live_video.folder_of(self.work)
        self.program = FAKE_GO2RTC.encode()
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as z:
            z.writestr(live_video.EXE, self.program)
        self.zip = data.getvalue()
        sha = lambda b: hashlib.sha256(b).hexdigest()
        for name, value in (("ZIP_SHA256", sha(self.zip)), ("EXE_SHA256", sha(self.program)), ("IDLE", 0.4),
                            ("_command", lambda exe, config: [sys.executable, exe, "-c", config])):
            p = unittest.mock.patch.object(live_video, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.cfg = {"work_dir": self.work, "local_camera": {"ip": "127.0.0.1", "cert": "x", "secret": "x", "video": True}}

    def install(self, data=None):
        import io
        with unittest.mock.patch.object(self.lv.urllib.request, "urlopen", lambda url, timeout: io.BytesIO(data or self.zip)), \
                unittest.mock.patch.object(self.lv.sys, "platform", "win32"):
            self.lv.install(self.folder)

    def video(self):
        live = self.lv.LiveVideo(self.cfg)
        self.addCleanup(live.close)
        return live

    def test_the_real_fingerprints_are_pinned(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("lv", self.lv.__file__)
        real = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(real)
        self.assertTrue(real.URL.startswith("https://github.com/AlexxIT/go2rtc/releases/download/v" + real.VERSION + "/"))
        self.assertRegex(real.ZIP_SHA256 + real.EXE_SHA256, r"^[0-9a-f]{128}$")

    def test_only_the_expected_program_is_kept_and_opened(self):
        with self.assertRaisesRegex(self.lv.CameraError, "huella"):
            self.install(self.zip + b"x")
        self.assertFalse(os.path.exists(self.folder))
        with unittest.mock.patch.object(self.lv, "EXE_SHA256", "0" * 64), self.assertRaisesRegex(self.lv.CameraError, "huella"):
            self.install()
        self.assertFalse(os.path.exists(self.folder))
        self.install()
        self.assertTrue(self.lv.installed(self.folder))
        with open(self.lv.exe_path(self.folder), "ab") as f:
            f.write(b"# changed")
        live = self.video()
        with self.assertRaisesRegex(self.lv.CameraError, "no es el esperado"):
            live.open()
        self.assertFalse(live.running)

    def test_it_runs_only_while_somebody_watches(self):
        self.install()
        live = self.video()
        self.assertFalse(live.running)
        one, two = live.open(), live.open()
        proc = live._proc
        self.assertEqual(one.read(5), b"video")
        self.assertEqual(os.listdir(self.folder), [self.lv.VERSION])  # the settings, with the password, are gone
        live.release(one)
        time.sleep(0.8)
        self.assertTrue(live.running)  # somebody is still there
        live.release(two)
        for _ in range(50):
            if not live.running:
                break
            time.sleep(0.1)
        self.assertFalse(live.running)
        self.assertIsNotNone(proc.wait(10))  # closed, not just let go
        three = live.open()
        proc = live._proc
        live.close()
        self.assertIsNotNone(proc.wait(10))  # closed, not just let go
        live.release(three)
        self.assertRaises(self.lv.CameraError, live.open)

    def test_the_camera_without_video(self):
        self.install()
        self.cfg["local_camera"]["ip"] = "10.0.0.9"  # the fake answers 500, like go2rtc when the camera is off
        live = self.video()
        with self.assertRaisesRegex(self.lv.CameraError, "no da vídeo"):
            live.open()
        self.assertEqual(live._viewers, 0)
        self.cfg["local_camera"]["video"] = False
        with self.assertRaisesRegex(self.lv.CameraError, "no está activado"):
            live.open()

    def test_another_address_and_the_window_trying_it(self):
        self.install()
        p = unittest.mock.patch.object(self.lv.local_camera, "_dpapi", lambda name, data: data[::-1])
        p.start()
        self.addCleanup(p.stop)
        other = lambda path: self.lv.local_camera.set_up_other({}, "rtsp://127.0.0.1:8554/" + path, "", "", "")
        self.assertEqual(self.lv.probe(self.work, other("stream1")), "")
        self.assertIn("H265", self.lv.probe(self.work, other("h265")))
        with self.assertRaisesRegex(self.lv.CameraError, "usuario o la contraseña"):
            self.lv.probe(self.work, other("wrong"))
        with self.assertRaises(self.lv.CameraError) as e:
            self.lv.probe(self.work, self.lv.local_camera.set_up_other({}, "rtsp://a:s3creto@10.0.0.9/x", "", "", ""))
        self.assertNotIn("s3creto", str(e.exception))
        self.assertEqual(os.listdir(self.folder), [self.lv.VERSION])
        dafang = dict(self.cfg["local_camera"], **self.lv.local_camera._address({}, "rtsp", "rtsp://127.0.0.1:8554/h265", ("rtsp",)))
        self.assertIn("H265", self.lv.probe(self.work, dafang))  # the Dafang with its own address

    def test_through_the_server(self):
        import urllib.error
        import urllib.request
        import k4server
        self.install()
        cfg = k4server.normalize_config({"recipes": [{"name": "r"}], "orca_path": os.path.join(self.dir.name, "o.exe"),
                                         "web": {"password": "pagina"}, "local_camera": self.cfg["local_camera"]}, self.work)
        jobs = k4server.Jobs(cfg)
        self.addCleanup(jobs.close)
        server = k4server._Server(("127.0.0.1", 0), k4server.make_handler(cfg, jobs))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(lambda: (server.shutdown(), server.server_close()))
        base = f"http://127.0.0.1:{server.server_address[1]}"

        def ask(path, cookie=True):
            headers = {"Cookie": f"{k4server.COOKIE}={k4server.auth_cookie_value('pagina')}"} if cookie else {}
            return urllib.request.urlopen(urllib.request.Request(base + path, headers=headers), timeout=10)

        def status(path, cookie=True):
            with self.assertRaises(urllib.error.HTTPError) as e:
                ask(path, cookie)
            e.exception.close()
            return e.exception.code

        self.assertEqual(status("/api/localcam/video", cookie=False), 401)
        self.assertFalse(jobs.live_video.running)  # nobody got in: nothing started
        self.assertEqual(status("/api/localcam/video?src=rtsp://otra"), 404)  # the phone cannot choose what to open
        with ask("/localcam") as r:
            page = r.read()
            self.assertIn(b"const LIVE=true,PHOTOS=true", page)
            self.assertIn(b"if(!true)document", page)  # the Dafang's arrows
        with unittest.mock.patch.dict(cfg, local_camera={"kind": "rtsp", "rtsp": "rtsp://127.0.0.1:8554/x", "rtsp_url": "x",
                                                         "video": True}), ask("/localcam") as r:
            page = r.read()
            self.assertIn(b"const LIVE=true,PHOTOS=false", page)
            self.assertIn(b"if(!false)document", page)
        with ask("/api/localcam/video") as r:
            self.assertEqual(r.headers["Content-Type"], 'video/mp4; codecs="avc1.4D401F"')
            self.assertEqual(r.read(10), b"videovideo")
            self.assertTrue(jobs.live_video.running)
        for _ in range(80):  # the phone left
            if not jobs.live_video.running:
                break
            time.sleep(0.1)
        self.assertFalse(jobs.live_video.running)
        cfg["local_camera"] = dict(self.cfg["local_camera"], video=False)
        with ask("/localcam") as r:
            self.assertIn(b"const LIVE=false", r.read())
        self.assertEqual(status("/api/localcam/video"), 502)


if __name__ == "__main__":
    unittest.main()
