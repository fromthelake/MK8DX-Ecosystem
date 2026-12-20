package nl.mariokart8.iconmatcher;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertTrue;

import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;

/** The same accept rules as python/tests/test_result_proposal.py and ts/sharedResultProposal.test.mjs:
 * a character accepted on its icon alone needs a clear score, a kart or glider colour taken from an
 * unaccepted character is not settled, and a flag whose pattern rank disagrees needs a clear colour score. */
public class ResultProposalAcceptTest {
    private static JSONObject read(String kind, String profile, String accepted, Object[][] top) throws Exception {
        JSONArray items = new JSONArray();
        for (Object[] item : top) {
            items.put(new JSONObject().put("id", item[0]).put("familyId", item[1]).put("score", item[2]));
        }
        return new JSONObject().put("schema", "mk8dx.visual-field-read.v1").put("kind", kind).put("profile", profile)
                .put("top", items).put("top1Id", top[0][0]).put("acceptedId", accepted == null ? JSONObject.NULL : accepted)
                .put("status", accepted == null ? "unknown" : "accepted").put("cropPixelSha256", "c").put("catalogSha256", "k");
    }

    private static JSONObject chosen(String id, String family, String... evidence) throws Exception {
        return new JSONObject().put("chosen", new JSONObject().put("id", id).put("familyId", family)
                .put("status", "accepted").put("evidence", new JSONArray(evidence)));
    }

    private static JSONObject pattern(Object[][] top) throws Exception {
        JSONArray items = new JSONArray();
        for (Object[] item : top) items.put(new JSONObject().put("id", item[0]).put("score", item[1]));
        return new JSONObject().put("mode", "full_rgb_ncc").put("cropPixelSha256", "c").put("top", items);
    }

    private static JSONObject field(JSONObject owner, String field) throws Exception {
        return ResultProposal.compose(owner).getJSONObject("fields").getJSONObject(field);
    }

    private static boolean has(JSONObject field, String evidence) throws Exception {
        JSONArray items = field.getJSONArray("evidence");
        for (int i = 0; i < items.length(); i++) if (evidence.equals(items.getString(i))) return true;
        return false;
    }

    private static JSONObject owner(double characterScore, JSONObject characterContext) throws Exception {
        JSONObject character = read("characters", "result", "character_variant.yoshi.021_white", new Object[][]{
                {"character_variant.yoshi.021_white", "character.yoshi", characterScore},
                {"character.rosalina", "character.rosalina", .786}});
        JSONObject glider = read("gliders", "result", null, new Object[][]{
                {"glider_variant.super_glider.032_rosalina", "glider.super_glider", .79},
                {"glider_variant.super_glider.044_yoshi", "glider.super_glider", .77}});
        return new JSONObject()
                .put("character", new JSONObject().put("shared_icon_qa", character).put("character_text_qa", characterContext))
                .put("glider", new JSONObject().put("shared_icon_qa", glider).put("part_text_qa",
                        chosen("glider_variant.super_glider.042_white", "glider.super_glider",
                                "visual_family", "text_family", "character_part_relation")));
    }

    @Test
    public void aCharacterAcceptedOnItsIconAloneNeedsAClearScoreAndItsCatalogColourFollows() throws Exception {
        JSONObject visualOnly = chosen("character_variant.yoshi.021_white", "character.yoshi", "visual");
        JSONObject weak = owner(.806, visualOnly);
        JSONObject character = field(weak, "character");
        assertTrue(character.isNull("acceptedId"));
        assertEquals("character_variant.yoshi.021_white", character.getString("selectedId"));
        assertTrue(has(character, "weak_visual_character"));
        assertEquals("visual", character.getJSONArray("top").getJSONObject(0).getString("basis"));
        JSONObject glider = field(weak, "glider");
        assertTrue(glider.isNull("acceptedId"));
        assertEquals("glider_variant.super_glider.042_white", glider.getString("selectedId"));
        assertTrue(has(glider, "character_colour_unaccepted"));

        JSONObject clear = owner(.83, visualOnly);
        assertEquals("character_variant.yoshi.021_white", field(clear, "character").getString("acceptedId"));
        assertEquals("glider_variant.super_glider.042_white", field(clear, "glider").getString("acceptedId"));
        JSONObject named = owner(.806, chosen("character_variant.yoshi.021_white", "character.yoshi",
                "visual_family", "exact_name"));
        assertEquals("character_variant.yoshi.021_white", field(named, "character").getString("acceptedId"));
        JSONObject panel = new JSONObject().put("character", new JSONObject().put("shared_icon_qa",
                read("characters", "ghost_select", "character_variant.yoshi.021_white", new Object[][]{
                        {"character_variant.yoshi.021_white", "character.yoshi", .806},
                        {"character.rosalina", "character.rosalina", .786}})));
        assertEquals("character_variant.yoshi.021_white", field(panel, "character").getString("acceptedId"));
    }

    private static JSONObject flag(String first, double score, JSONObject shape) throws Exception {
        JSONObject read = read("flags", "result", first, new Object[][]{
                {first, first, score}, {"country.cy", "country.cy", .772}, {"country.jp", "country.jp", .754}});
        return new JSONObject().put("flag", new JSONObject().put("shared_icon_qa", read.put("shape_rank_qa", shape)));
    }

    @Test
    public void aFlagWhosePatternRankDisagreesNeedsAClearColourScore() throws Exception {
        JSONObject third = pattern(new Object[][]{{"country.aw", .345}, {"country.nz", .284}, {"country.ar", .278}});
        JSONObject decided = field(flag("country.ar", .805, third), "flag");
        assertTrue(decided.isNull("acceptedId"));
        assertEquals("country.ar", decided.getString("selectedId"));
        assertTrue(has(decided, "flag_pattern_disagreement"));
        JSONObject absent = pattern(new Object[][]{{"country.ua", .63}, {"country.aw", .52}, {"country.az", .46}});
        assertTrue(field(flag("country.ar", .805, absent), "flag").isNull("acceptedId"));
        JSONObject es = pattern(new Object[][]{{"country.es", .77}, {"country.by", .74}, {"country.ml", .71}});
        assertEquals("country.mr", field(flag("country.mr", .857, es), "flag").getString("acceptedId"));
        JSONObject tie = pattern(new Object[][]{{"country.lu", .82}, {"country.nl", .80}, {"country.py", .79}});
        assertEquals("country.nl", field(flag("country.nl", .82, tie), "flag").getString("acceptedId"));
        JSONObject stale = pattern(new Object[][]{{"country.aw", .345}, {"country.nz", .284}, {"country.ar", .278}})
                .put("cropPixelSha256", "x");
        assertEquals("country.ar", field(flag("country.ar", .805, stale), "flag").getString("acceptedId"));
    }
}
