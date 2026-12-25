import unittest
from content_system.stick_render import apply_brief


class Brief(unittest.TestCase):
    def setUp(self):
        self.key="a"*64
        self.row=dict(environment="library",colors="white, blue",attire="",props="",materials="")
        self.brief=dict(observed={self.key:self.row},sources={self.key:{}},proposed="ignored")
        self.story=dict(assets={"p":dict(name="library")})
        self.shot=dict(geometry=dict(terrain="library"),cast=[])

    def apply(self,brief):
        apply_brief(self.story,dict(place_id="p",cast=[]),self.shot,brief)
        return self.shot["geometry"]

    def test_provenance(self):
        self.assertEqual(self.apply(self.brief),dict(terrain="library",palette=["ivory","navy"],sourceIds=[self.key]))

    def test_fallback(self):
        for bad in [None,{},dict(self.brief,sources={}),dict(self.brief,observed={self.key:dict(self.row,props="<script>")})]:
            self.assertEqual(self.apply(bad),dict(terrain="library"))
        self.row["environment"]="harbor"
        self.assertEqual(self.apply(self.brief),dict(terrain="library"))

    def test_story_color_wins(self):
        self.story["narration"]="The library walls were red."
        self.assertEqual(self.apply(self.brief),dict(terrain="library"))
