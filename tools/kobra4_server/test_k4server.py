"""Tests for the pure parts of the Kobra 4 server mode: python -m unittest test_k4server (no network needed)."""

import json
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import anycubic_cloud as ac  # noqa: E402
import slicing  # noqa: E402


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


class CameraPhoto(unittest.TestCase):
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
            # a print from elsewhere: same material, closest colour
            slots = [{"slot": 1, "loaded": True, "type": "PLA", "color": "#FF0000"},
                     {"slot": 2, "loaded": True, "type": "PLA", "color": "#0000FF"}]
            s.account([self.project(9, [20], name="otra.gcode", types="PLA", colours=[[0, 0, 250]])], lambda: slots)
            self.assertEqual(s.remaining()["2"], 200)
            self.assertEqual(s.shortage([500, 1], [{"paint_index": 0, "ams_index": 1}]),
                             ["la ranura 2 necesita ~500 g y le quedan ~200 g"])
            self.assertEqual(s.shortage([5], [{"paint_index": 0, "ams_index": 0}]), [])
            s.set(2, 0)
            self.assertNotIn("2", s.remaining())
            with self.assertRaises(ValueError):
                s.set(1, "mucho")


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


if __name__ == "__main__":
    unittest.main()
