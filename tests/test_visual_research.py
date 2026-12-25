import io, tempfile, unittest
from unittest.mock import patch
from content_system import visual_research as vr


class Research(unittest.TestCase):
    def test_allowlist(self):
        self.assertEqual(vr.normalize(" Chemistry   LABORATORY "), "chemistry laboratory")
        for q in ["name@example.com","abc;open","https://example.org"]:
            with self.assertRaises(ValueError):
                vr.discover(q)

    def test_network(self):
        for url in ["http://localhost", "https://thumb.wikimedia.org@evil.test/wikipedia/commons/thumb/a",
                    "https://upload.wikimedia.org/private"]:
            with self.assertRaises(ValueError):
                vr.fetch(url,True)
        self.assertIsNone(vr.NoRedirect().redirect_request(None))

    def test_cache(self):
        data = io.BytesIO()
        vr.Image.new("RGB",(16,16)).save(data,"PNG")
        with tempfile.TemporaryDirectory() as d, patch.object(vr,"CACHE",vr.Path(d)), patch.object(
                vr,"fetch",return_value=(data.getvalue(),"image/png")) as get:
            ref = dict(original="a", thumbnail="stub")
            self.assertEqual(vr.picture(ref),vr.picture(ref))
            get.assert_called_once()
            get.return_value = data.getvalue(), "image/jpeg"
            with self.assertRaises(ValueError):
                vr.picture(dict(ref,original="b"))

    def test_observation(self):
        row = dict.fromkeys(vr.FIELDS,"")
        self.assertEqual(vr.validate(row),row)
        for bad in [dict(row,command="run"),dict(row,props="<script>")]:
            with self.assertRaises(ValueError):
                vr.validate(bad)

    def test_partial_vision_keeps_source_ids(self):
        import json, contextlib
        from content_system import vision
        keys = ["a"*64,"b"*64,"c"*64]
        brief = dict(sources=dict.fromkeys(keys), errors=[])
        row = dict.fromkeys(vr.FIELDS,"")
        def reply(text):
            return json.dumps({"choices":[{"message":{"content":text},"finish_reason":"stop"}]})
        with tempfile.TemporaryDirectory() as d, patch.object(vr,"CACHE",vr.Path(d)), patch.object(
                vr,"gpu_slot",return_value=contextlib.nullcontext()), patch.object(
                vision,"vision_server",return_value=contextlib.nullcontext("local")), patch.object(
                vision,"projector_path",return_value="fake"), patch.object(vision,"request",side_effect=[
                    reply('{"broken":'), reply(json.dumps(dict(row,props="jar"))), reply(json.dumps(row))]):
            for k in keys:
                (vr.CACHE/(k+".png")).write_bytes(b"stub")
            vr.analyze(brief,None)
        self.assertEqual(list(brief["observed"]),[keys[1]])
        self.assertEqual([e[0] for e in brief["errors"]],[keys[0],keys[2]])
        self.assertEqual(brief["vision"][keys[0]]["error"],"JSONDecodeError")

    def test_public_sources(self):
        from content_system import public_sources as ps
        self.assertEqual(vr.normalize("  telescope dome "),"telescope dome")
        for url in ["http://example.org","https://a:b@example.org","https://example.org/?key=x"]:
            with self.assertRaises(ValueError):
                ps.destination(url)
        with patch.object(ps.socket,"getaddrinfo",return_value=[(0,0,0,0,("127.0.0.1",443))]):
            with self.assertRaises(ValueError):
                ps.PublicConnection("example.org").connect()
        with patch.object(ps,"rules"), patch.object(ps,"read",return_value="<title>Glass dome</title>"):
            row=ps.page("example.org",["dome"])
            self.assertEqual((row["use"],row["license"]),("reference_only","unknown"))

    def test_shortlist(self):
        def row(key,title):
            return dict(original=key,page="File:"+title)
        rows=[row("a","other"),row("b","glass_dome"),row("b","duplicate"),
              row("c","glass_dome"),row("d","glass")]
        with patch.object(vr,"previews",return_value=[]), patch.object(vr,"google_status",return_value="blocked"), patch.object(vr,"candidates",return_value=rows):
            chosen,report=vr.shortlist("glass dome")
            self.assertEqual([r["original"] for r in chosen],["b","d","a"])
            self.assertEqual(report["limit"],20)
            self.assertEqual(report["google_candidates"],0)
            self.assertEqual(vr.bounded(30),30)
            for n in [0,31,False]:
                with self.assertRaises(ValueError):
                    vr.shortlist("glass dome",n)

    def test_diverse(self):
        rows=[dict(page="File:glass",width=w,height=w,signature=h) for w,h in [(200,0),(1200,1),(800,65535)]]
        self.assertEqual([r["width"] for r in vr.diverse(rows,["glass"])],[1200,800])
