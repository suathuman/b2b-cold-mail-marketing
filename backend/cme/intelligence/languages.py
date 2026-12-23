"""One code per language, whatever a document or source calls it. Unknown names stay as they are."""
import re
NAMES = dict(de="deu ger german deutsch almanca", en="eng english englisch ingilizce", fr="fra fre french französisch fransızca", it="ita italian italienisch italyanca", es="spa spanish spanisch ispanyolca",
             nl="nld dut dutch niederländisch felemenkçe hollandaca", tr="tur turkish türkisch türkçe", pl="pol polish polnisch lehçe", pt="por portuguese portugiesisch portekizce", cs="ces cze czech tschechisch çekçe", da="dan danish dänisch danca", sv="swe swedish schwedisch isveççe",
             fi="fin finnish finnisch fince", el="ell gre greek griechisch yunanca", hu="hun hungarian ungarisch macarca", ro="ron rum romanian rumänisch romence", bg="bul bulgarian bulgarisch bulgarca", hr="hrv croatian kroatisch hırvatça", sk="slk slo slovak slowakisch slovakça",
             sl="slv slovenian slowenisch slovence", et="est estonian estnisch estonca", lv="lav latvian lettisch letonca", lt="lit lithuanian litauisch litvanca", no="nor norwegian norwegisch norveççe", ga="gle irish irisch irlandaca", mt="mlt maltese maltesisch maltaca",
             ar="ara arabic arabisch arapça", ru="rus russian russisch rusça", uk="ukr ukrainian ukrainisch ukraynaca", sr="srp serbian serbisch sırpça", sq="sqi alb albanian albanisch arnavutça", bs="bos bosnian bosnisch boşnakça", mk="mkd macedonian mazedonisch makedonca", ku="kur kurdish kurdisch kürtçe",
             fa="fas persian persisch farsça farsi", he="heb hebrew hebräisch ibranice", zh="zho chinese chinesisch çince mandarin", ja="jpn japanese japanisch japonca", ko="kor korean koreanisch korece", rm="roh romansh rätoromanisch romanşça", ca="cat catalan katalanisch katalanca")
CODE = {w: k for k, v in NAMES.items() for w in [k, *v.split()]}
WORDS = dict(en="the and of to is are for with from your you we per on by an that it in into not no without up all every each before after when",
             de="der die das und für mit von ist sind wir sie ihr ihre auf aus bei zu nicht ein eine pro ohne im am zum zur wird werden den dem des kein keine nach vor alle über",
             tr="ve bir için ile bu da de daha her olarak çok en gibi kadar sonra önce değil yok var göre ya veya")
def written_in(text):
    """Language of a text by its small words, or None when that is not clear."""
    w = re.findall(r"[^\W\d_]+", text.lower()); s = sorted(((sum(x in set(v.split()) for x in w), k) for k, v in WORDS.items()), reverse=True)
    return s[0][1] if s[0][0] >= 3 and s[0][0] >= 2 * s[1][0] else None
def code(name): n = str(name).strip().lower(); return CODE.get(n, n)
