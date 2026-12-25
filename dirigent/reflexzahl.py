"""Eine Zahl aus einem kleinen Bild lesen: den Stand, den ein Spiel selbst anzeigt. Beim Üben ist das das Mass, und kein Claude muss dafür nach jeder Runde hinsehen.

Nur Ziffern, keine Schrift: Was sich vom Grund abhebt, wird in Zeichen zerlegt, auf ein kleines Gitter gebracht und mit gemalten Ziffern verglichen (ZIFFERN, zwölf Schnitte, gemalt mit freien Schriften).
Im Zweifel sagt es nichts: Eine falsche Zahl lenkt das Üben in die falsche Richtung, eine fehlende kostet nur eine Ablesung. Darum muss jede Ziffer klar gewinnen, alle müssen gleich hoch in einer Reihe stehen,
und findet es zwei Lesarten, gilt keine. Eine fremde Schrift lernt es von dem, was Claude im Bild las (lerne).
"""
from __future__ import annotations

import base64
import functools
import zlib

H, B = 14, 10  # das Gitter
SICHER, KLAR = 0.76, 0.05  # so ähnlich muss die beste Ziffer sein, und um so viel ähnlicher als die nächste andere
HOCH_AB, BREIT_BIS, HOCH_BIS = 7, 700, 160  # kleiner ist keine Ziffer zu lesen; grösser ist es keine Anzeige


@functools.lru_cache(maxsize=512)
def _wiegt(n: int, m: int):
    """m Fächer über n Pixel: welcher Anteil jedes Pixels in welches Fach gehört."""
    import numpy as np
    ab, bis = np.arange(m)[:, None] * n / m, np.arange(1, m + 1)[:, None] * n / m
    w = np.clip(np.minimum(bis, np.arange(1, n + 1)) - np.maximum(ab, np.arange(n)), 0, None)
    return w / w.sum(axis=1, keepdims=True)


def gitter(stueck):
    """Ein Zeichen (0 bis 1 je Pixel) auf dem Gitter, ohne Mittel und auf Länge eins: Dann ist das Produkt mit einem anderen ihre Ähnlichkeit."""
    v = (_wiegt(stueck.shape[0], H) @ stueck @ _wiegt(stueck.shape[1], B).T).ravel()
    v = v - v.mean()
    return v / max(float((v * v).sum()) ** 0.5, 1e-6)


@functools.lru_cache(maxsize=1)
def _vorlagen():
    """(Zeichen, Breite durch Höhe, Gitter) der gemalten Ziffern und einiger Buchstaben, die keine sind."""
    import numpy as np
    roh = zlib.decompress(base64.b85decode(ZIFFERN))
    n = 2 + H * B // 2
    namen, breit, aus = [], [], []
    for i in range(0, len(roh), n):
        halb = np.frombuffer(roh[i + 2:i + n], np.uint8)
        v = np.stack([halb >> 4, halb & 15], axis=1).ravel().astype(float)
        v -= v.mean()
        namen.append(chr(roh[i]))
        breit.append(roh[i + 1] / 100)
        aus.append(v / max(float((v * v).sum()) ** 0.5, 1e-6))
    return namen, np.array(breit), np.array(aus)


def _teile(maske, ohne_rand: bool = False):
    """Was zusammenhängt, als Kästen (oben, unten, links, rechts). ohne_rand: stattdessen dieselbe Maske ohne alles, was an den Rand des Bildes stösst."""
    import numpy as np
    m = np.zeros((maske.shape[0], maske.shape[1] + 2), np.int8)
    m[:, 1:-1] = maske
    d = np.diff(m, axis=1)
    (zy, ab), (_, bis) = np.nonzero(d == 1), np.nonzero(d == -1)
    n = len(zy)
    if not n or n > 4000:
        return maske & False if ohne_rand else []
    zeile, links, rechts, zu = zy.tolist(), ab.tolist(), bis.tolist(), list(range(n))

    def wurzel(i: int) -> int:
        while zu[i] != i:
            zu[i] = zu[zu[i]]
            i = zu[i]
        return i
    p = 0
    for i in range(n):
        while zeile[p] < zeile[i] - 1 or zeile[p] == zeile[i] - 1 and rechts[p] < links[i]:
            p += 1
        q = p
        while q < i and zeile[q] == zeile[i] - 1 and links[q] <= rechts[i]:
            a, b = wurzel(q), wurzel(i)
            zu[max(a, b)] = min(a, b)
            q += 1
    aus: dict[int, list[int]] = {}
    for i in range(n):
        k = aus.setdefault(wurzel(i), [zeile[i], zeile[i] + 1, links[i], rechts[i]])
        k[1], k[2], k[3] = max(k[1], zeile[i] + 1), min(k[2], links[i]), max(k[3], rechts[i])
    if ohne_rand:
        innen, (hoch, breit) = maske.copy(), maske.shape
        rand = {w for w, (o, u, l, r) in aus.items() if o == 0 or u == hoch or l == 0 or r == breit}
        for i in range(n):
            if wurzel(i) in rand:
                innen[zeile[i], links[i]:rechts[i]] = False
        return innen
    return [tuple(k) for k in aus.values()]


def _masken(bild):
    """Woraus die Schrift bestehen könnte, je als Bild von 0 bis 1: was heller ist als der Grund, was dunkler, und jede Farbe, die oft vorkommt (Schrift über einem bewegten Feld)."""
    import numpy as np
    f = bild.astype(float)
    hell = f @ (0.3, 0.59, 0.11)
    grob = (bild >> 5).astype(np.int32) @ (64, 8, 1)
    zahl = np.bincount(grob.ravel(), minlength=512)
    grund = float(np.median(hell[grob == zahl.argmax()]))
    oben, unten = float(np.percentile(hell, 99.5)), float(np.percentile(hell, 0.5))
    if oben - grund > 50:
        yield np.clip((hell - grund) / (oben - grund), 0, 1)
    if grund - unten > 50:
        yield np.clip((grund - hell) / (grund - unten), 0, 1)
    for weich in ([np.clip((hell - unten) / (grund - unten), 0, 1)] if grund - unten > 50 else []) + ([np.clip((oben - hell) / (oben - grund), 0, 1)] if oben - grund > 50 else []):
        yield np.where(_teile(weich > 0.5, ohne_rand=True), weich, 0.0)  # Schrift mit einem Rand darum: was der Rand umschliesst, auch wenn es dieselbe Farbe hat wie der Grund
    for k in np.argsort(-zahl)[1:5]:
        if zahl[k] >= 0.02 * grob.size:
            c = np.median(f[grob == k], axis=0)
            yield np.clip(1 - np.abs(f - c).max(axis=2) / 90, 0, 1)


def _reihen(weich, gelernt):
    """Jede Reihe gleich hoher Zeichen, die höchste zuerst: [(Zeichen oder "?", Kasten, wie ähnlich)], von links nach rechts; Punkte und Kommas als ".". Ziffern sind so hoch wie Grossbuchstaben, darum steht die Zahl
    in einer der höchsten; was oben oder unten an den Rand stösst, ist eine Linie und kein Zeichen."""
    import numpy as np
    rand = weich.shape[0]
    alle = [k for k in _teile(weich > 0.5) if k[1] - k[0] >= 2 or k[3] - k[2] >= 2]
    alle = [k for k in alle if not any(k is not a and a[0] < k[0] and k[1] < a[1] and a[2] < k[2] and k[3] < a[3] for a in alle)]  # das Loch in einer Null ist kein Zeichen
    teile, linien = [k for k in alle if k[0] > 0 and k[1] < rand], [k for k in alle if k[0] == 0 or k[1] == rand]
    hohe = [k for k in teile if HOCH_AB <= k[1] - k[0] <= HOCH_BIS and k[3] - k[2] <= 1.3 * (k[1] - k[0])]
    if not hohe or len(teile) > 80:
        return
    namen, breit, vorlagen = _vorlagen()
    if gelernt:
        namen, breit, vorlagen = [*namen, *(g[0] for g in gelernt)], np.concatenate([breit, [g[1] for g in gelernt]]), np.vstack([vorlagen, *(g[2] for g in gelernt)])
    offen, spitze = sorted(hohe, key=lambda k: k[0] - k[1]), max(k[1] - k[0] for k in hohe)
    while offen and offen[0][1] - offen[0][0] >= 0.7 * spitze:
        o0, u0 = offen[0][:2]
        spiel = max(1.5, 0.1 * (u0 - o0))
        beste = {k for k in offen if abs(k[0] - o0) <= spiel and abs(k[1] - u0) <= spiel}
        offen = [k for k in offen if k not in beste]
        hoch, unten = u0 - o0, max(k[1] for k in beste)
        aus = [("?", k, 0.0) for k in linien if k[0] < unten and k[1] > o0]  # vielleicht klebt daran eine Ziffer
        for k in teile:
            o, u, l, r = k
            if max(u - o, r - l) < 0.09 * hoch or k not in beste and sum(max(min(r, z[3]) - max(l, z[2]), 0) for z in beste) >= 0.4 * (r - l):  # ein Krümel vom Rand der Schrift, oder ein Rest unter oder zwischen zwei Ziffern
                continue
            if k in beste:
                stueck = weich[o:u, l:r]
                if (r - l) < 0.36 * (u - o) and stueck.mean() > 0.78:  # ein Strich
                    aus.append(("1", k, 0.9))
                    continue
                wie = vorlagen @ gitter(stueck) - 0.3 * np.abs(np.log((r - l) / (u - o) / breit))
                i = int(wie.argmax())
                zweite = max((float(w) for n, w in zip(namen, wie) if n != namen[i]), default=0.0)
                aus.append((namen[i] if namen[i].isdigit() and wie[i] >= SICHER and wie[i] - zweite >= KLAR else "?", k, float(wie[i])))
            elif u - o <= 0.5 * hoch and r - l <= 0.42 * hoch and unten - 0.35 * hoch < u and o >= unten - 0.35 * hoch:
                aus.append((".", k, 1.0))
            elif u - o > 0.3 * hoch and u > unten - 1.1 * hoch and o < unten - 0.1 * hoch:  # etwas anderes in derselben Reihe: ein kleiner Buchstabe, ein Doppelpunkt, ein Strich
                aus.append(("?", k, 0.0))
        yield sorted(aus, key=lambda z: z[1][2])


def _zahl(zeichen) -> tuple[str, float, float] | None:
    """(Ziffern, Wert, die unsicherste Ziffer) des letzten Worts der Reihe, wenn es eine Zahl ist. Davor darf etwas stehen ("Punkte: 745"), danach nichts: Dann fehlte ihr vielleicht das Ende."""
    if not zeichen:
        return None
    while len(zeichen) > 1 and zeichen[-1][0] == ".":
        zeichen = zeichen[:-1]
    hoch, wort = max(k[1] - k[0] for _, k, _ in zeichen), [zeichen[-1]]
    for z in reversed(zeichen[:-1]):
        if wort[0][1][2] - z[1][3] > 0.6 * hoch:
            break
        wort.insert(0, z)
    while wort[0][0] == "." and len(wort) > 1:
        wort = wort[1:]
    text = "".join(z for z, _, _ in wort)
    if "?" in text or not text[0].isdigit() or not text[-1].isdigit() or set(text) == {"1"} and any(z == "?" for z, _, _ in zeichen):  # lauter Striche zwischen Unlesbarem sind keine Eins
        return None
    teile = text.split(".")
    if not all(teile):
        return None
    ganz = len(teile) == 1 or all(len(t) == 3 for t in teile[1:]) and len(teile[0]) <= 3  # 1,234 und 1.234: Tausender
    if not ganz and len(teile) > 2:
        return None
    return "".join(teile), float("".join(teile)) if ganz else float(f"{teile[0]}.{teile[1]}"), min(s for z, _, s in wort if z != ".")


def _laenge(zeichen) -> int:
    """So viele Zeichen hat das letzte Wort dieser Reihe, lesbar oder nicht."""
    zeichen = [k for z, k, _ in zeichen if z != "."]
    if not zeichen:
        return 0
    n, hoch = 1, max(k[1] - k[0] for k in zeichen)
    for davor, k in zip(zeichen[-2::-1], zeichen[:0:-1]):
        if k[2] - davor[3] > 0.6 * hoch:
            break
        n += 1
    return n


def lies(bild, gelernt=()) -> float | None:
    """Die eine Zahl, die darin steht; None, wenn es keine, mehrere oder keine sichere ist."""
    if bild is None or bild.ndim != 3 or min(bild.shape[:2]) < HOCH_AB or bild.shape[1] > BREIT_BIS or bild.shape[0] > 2 * HOCH_BIS:
        return None
    lesarten, lang = {}, 0
    for weich in _masken(bild):
        for reihe in _reihen(weich, gelernt):
            lang = max(lang, _laenge(reihe))
            if (z := _zahl(reihe)) is not None:
                lesarten[z[:2]] = max(lesarten.get(z[:2], 0.0), z[2])
                break
    if len(lesarten) != 1:  # keine, oder dieselbe Schrift einmal so und einmal anders
        return None
    (ziffern, wert), = lesarten
    return wert if len(ziffern) >= lang or len(ziffern) > 2 and wert == int(wert) and len(ziffern) >= 0.6 * lang else None  # anders betrachtet stehen da mehr Zeichen: Dann ist es nur ein Bruchstück


def lerne(bild, wert: float) -> list[tuple]:
    """Claude las hier diese Zahl, und die eigene Ablesung war unsicher: So sehen ihre Ziffern in dieser Schrift aus. [] , wenn nicht genau so viele Zeichen dastehen."""
    ziffern = f"{wert:g}".replace("-", "").replace(".", "")
    if bild is None or "e" in ziffern:
        return []
    for weich in _masken(bild):
        z = [(k, n) for n, k, _ in next(_reihen(weich, ()), []) if n != "."]
        if len(z) == len(ziffern):
            return [(ziffer, max((k[3] - k[2]) / (k[1] - k[0]), 0.05), gitter(weich[k[0]:k[1], k[2]:k[3]])) for ziffer, (k, _) in zip(ziffern, z)]
    return []


ZIFFERN = (
    'c-ozO34B!5+4pm2CbMPvZmg{WS;n+|TWd{*)dk255>RBx6b*G{Vqc-I%-E{Y*UH3h(xOagzrHnAn4vq^I>9a~Ad^^^Vv!-yT2Ycq5?Lh4+>&KxGRr;R|G7zkQWw6)pMUS2bMCq4Jm)#j^Zd_wuFiRMWBe7e<Q`QTtJ<k_DCj5iXv|55oGKFuK}4z!`Yjh^xk{?C1C{m1'
    '=q5BUb@mSx;U@7OV4kG9iT;1!_GYoQIU?{kZSD<<c*h~0e?aNEhiFO$uQq9byc{4u1qikiS#u7e&`VrFCPQos(OfQ453F0aj++tFtFPXty(Vwk`a`7+9WP0u)I18XCFxT$LfgqFMrHc^ibw~3v+!Fa9;HEZqRr9VZ-1z^J){i$nr2*$M+9D0t2#(}H|ij351`r)*hNu?'
    'c?eM11b9XU#5+6H&Ru)=s(aBGs+@$GE-!j@$opDDL%p{NKaIh!Ryha-8Ru2k%#8MO_qZzt?uw-9LwEAfa$A2Uwy*EX{fcJIr}OspH%YNQ>)Z1aL~?By)k5xbWQr{o#~o__s!+SyM%I+#$5cf;B;^8rGG@!#$(}Ul9*u3M#qrnZl6flnlWS;bc$fuOHVE*w0Ae1zm1S*b'
    'kyV~xf%7XAOjTZ%=KyadS2w>EL%4LF^tgCOF3B`R+XG>;r9vJur2~y*NtGO(wzf@*h>SdCv@Y~g1X`2Ul?Wh-2&!bN@mQ~6Q~ZGAGPD!_BbBBfQ0haCRN8||mLw)VFT+<_w4O?|>ePxiG~;gV4>^)9$V+o4M<k*^OXY7L%Q_}?_1{DDZX`)p7w93`Uqla!9@vlBn}Gp7'
    'PDhFM(9>iXA)jm>p6>PJLkQvWU$4I7kk?73q0M;m*t>vT^Ov%mzim+Vtk()K;)}eE_&LIp*@=It|0L+QdVyZ0U<8#7%3s%OXdw5<0yk@8PCVMsaKFId=`^^ursfJRO^H=?b<58z)u9=Gx;`(we5{?{u3Psg4~<TPduwXuap|D=UR~W+&Mf^`xM~S2*uD>gY)wr~7q_Ej'
    '>+0&dKC+$;i<ja*)x8-qbU8D0@%xl9bh#;m3(B$z30`YiR+>yT^g3gTJ1Iln4uCl;<JmwPz?xoC&5MivQ`p+v{Dj`+r8f!>nK7AU7nws;6ip7%vOwZ_dNPps7QG!vxXu|2BnrRY8c5ilZVV($symR7;uJ{Gd<GhaWmgNVf`}Lb<j})NCgcQEwE%2G07C{qAt#`!1z;Nn'
    '82SJdQUH}A!xqDXdDjj&MDvqsFQ#%z24E5ZBZDO;rhRs8k~`iA)%Xg1=;SjjU&?hT*YNl#L?<aMx{#B>joU661xZ+G(MXx%*&|$KfLOZqfU^B8;t_x$bL};{8Z|V;8ybk%I{jx*x0t6tcDBF<qbr8>o((jSEm4wP7i*Os7XOe}T+hpF^9GFZ-C8#pM~a%ra>Bl!3R?1p'
    'sLC%T$;TG<_ZUm@F`}wlhlvWe9>RbIV2(_fZJ2wRzIxYTDhku{RMkpP(vm}TH$B*4sFnZsk9p<JmmjqhdAe`6=ihT^PJ!*0tz|{#SDT7zO&|F4H%K|R?I5WR%P8$5Q}Vi7*1t{k+MW%vx#vh(ePPp(b-&kf!jL#X`)Ttag~=7BMhfmHkMzL^IV|13gMb@dZdxnbTcvl%'
    'IBbSZ+<CpH6Qk{{Z6xckeUPfchCbTupg<k0X=!IW_uM^UG(HY)`HJbO_^VW|b&2rgdD7Amb_Tke8lW5A=+veNty2X40vW(1OKKNu7q09g^pdneRBBxb)wsLg^W?47+@NwAoV!X^j7t27QhAtGs-b$AN(Eh3+2$*8hL{5$$j2+mo^5zhp>GXr{NbwW=yJGulR6;$rAc{N'
    'kFSyPl5lQPUspv%MW=3^G<e@fxe1Co*`KhBD^1DgJZe-2)FgdT>APq3#bkI40Yz!<{yOquPKyIW#d2I|@gp^%M9mcxU{CbPaNF!SFOSpV^UEndTZk>{fvHPUY9kpnxNK6nRQX7_vs&-(zkpN>So&6+ELlffifp9#+#?(SVdCP594Kx^^bx0J?*oiVJt}`Wb@wAb-VnBZ'
    'kkS$XRhzf#rP4Hc{niAzoaSMwa^wNzvw<~t(beb0{cc}C9d7X*Hl+_i(9fLkIVo_$CzJ1N!SC8JNqI+(zqdNtqGBqOkcA<uPwxN&`{1}*50@N2QoN>TV5P`82c(5=;?mRL8<#!Vc-}rueMQk!HU9PmpHs6Co672_atxrhGqipp-0PIk4LSw;Fy-;DtFNwJeMZ4)pm5+3'
    '<HvoOM;j>bMOEDAfu2h7vjk1Uy3pW->{{?m!)C2g#1F>}yZhYD4=&gT2@Lq4{>idd%I~%gVTBvgFs}4WF&umC{qP5c2QfyoXyOh*qoqD#gG%(7AUai*fqFTYA)I;zYe)!xnRrwk42)7B6&WE{R>6b{b%@HxfNwPv)MoW6dS(4Fy@9C<A5z7BgxY}q#{lplX9ZvXmN?p='
    '@bc4P+Lc$m82>Z3BihvG9~Y@_qw8#iBMb_>vQ_jTq|@9qS-ekD6anU!1%hA&zI4o$>M;Gv%l5&4`EcEP*Y_V1>60dXlxE(52O>}ydPWs+?w?Y)Z6AB&pvc^Rhsbaf9S<qF=j0j7v0h=U4JyDU0Iohj>_Oql%S{rV(h>N|U<*LK=5p~(aq_RB;alQ2x+m3P=Ar;cIAf4r'
    'x9*X^Fk6DrC%#7fn?Eq1h>-=dNgr!K==}kIh~~84Jca-Zf7=)B)Ba4e7Ss7k|3(9ZHCQVC^wpPqJgDd};%7CjW}IBJM`-h7X_2DZoPrgsg;M0ry0mL!NefC_K$u>oORhfERaiZifTSi^S)efmaK}{3@`$84njdDVLu1NBJ^BTmq*#hQ0qoeNR~vpW4mhg$wUJznG8#)z'
    'AQMSaaI{+cf!bkIL=L5UMMo@&0&xOLgy(9tSf(bHspaW0as!twmcBLc3o5}6o?v#N=vEM{BvCz>K`ax>Mbn>CHLk9i6fJ`I+2KXkq}cH6Rd<ONmk?RUmpFcQ&eiFhCAUs#boEf#5Q1^*Xv_^xpgN`-g!r5QbNFn0s;WAQ4MHynaurmr9I|NZCivi`;Da90-UCdPR1b^i'
    '?BT&?@j`P<*XKDms0bI-=O0wtFrSsl365lAjVxn36v6Ve<0mN+X6^=o#~}W>9L}kK<#3r@)AZSx{?};33qMfW9OHb@!cEvx%m>@Z#eDG7E21y)5<f}84D78ZXEZzpeb)Xe&sfNFi5YY;?1AUBbOS2u0lP?%!3Px?d{B{}aR8KfTnzl6xmn%Ht4}@!Gw1ST?63U?_+Tyb'
    't}%ESd=Ld$=VjN-jP)?vN>31ABZE0R4`FvQ{=&~h_^~eSPc&;TU8wXon$$h(_p>zQ0F#iI6Z#Bi*yq;XTNQdAI%~<m*z5BpvClVXE^x%OE%zu0@J;ap@+H;dtFGZ89(+Cv*0rCd>xUHBRa!ZsFB_WRiHc`}lP4$mAWy`lb9Fvg3S!p*-e^xT?aQE3R_23i+N2QVe9;6S'
    '%m@xObikZhvdjnHH*8{ko@>~I;Z=eUHi9aa4xy4|6iX*Biz~Ah^<$OQrdGVDnqt}?;^2cuT`LmcgWmSS=bzHt)_ns%qIpXYabpfGyd(?$hDBJu4xH9o1N8{W$B7W0kr7MFX&I^THZmV<Eq`_OohQ8TjR`mdL%NG&*!i=`yj%OT6g%*MlAnfG@wShTn3Q_fG|vR+w|arM'
    'Tc1Ew#$yl0^ad8p9^-L8g`@=sNvFZBC;8xgb#>RAS?V0;JL7zC4x4yQWj=W7-DB`w@IfveR+$f;S^BSVmHX5boC&wqEEu<NtLj#WkFLkC_)6%)lq4Y1nBzs2qhJ%|tWe)vpp7?@;3&i^Fq4{$na{B%<#<B@PelEI%Ap*q_mXPnjP#$v3y_cQ2bV5{(&r0pkjmA}5n2<?'
    '{ES|RW@;;jqnW~n{n3ndZ&Ne_)re+5YofXn_%K-JhC!E9kzg2L2zmgOt$_1~0p}bC$f2o#s*QmBUVv#7fDi}ZWhfLLtS{}aIv?zTz)I49JPlxC`B|9{26aB@ALD}`#dw!5Qib*i#Ty>aAo`SIZiI9J{{+OG@rK7z?EUL0UOZ<QRSf+c(gr<%%2t4F1YpcwyX15}$SVGy'
    'L7hu+!Ze*Vfa>MgX=I@twp1zjV25rnRxDy06OW)$+UqAvqP&Idg9Y7G)M_0jSEDgS0XHvJ8Q~e0t&bOQ)w)4m)ce^aH;z%OuP#5%yz+0nhXd|NuWz6V`oJg0i<7m}#I%vB1qZJkD!*;(_f8Z(bpLaQ@;A*t)@qLy_l2!FiZz-M|J9pd4cyn&R)rB7g7O#cN7(1{P+;DB'
    'U^CCb0Gc&k-Apdb{MynzFw}u7J|IxNpc7A&wYZu<|3Les{_B@SIq(K~v<=%qY+DdwVvwQfu%?wedd7P$=@jPU<a|qQ-X{33D)7OUi{?pl5)*vTkd^N2?97#jfzDj$FT8E*fQaEM%zRali*AuN=c>U6bEe&W^S0i4IdjPPX>ji93*sgvp42K6@=6WUV$m=`2A(fz3?lXL'
    'K;AY4(e~{9yEXb&{1?ru>gd9*R|&*UG!~@fxkKI-%Hz#HsXul_MMaz!p{5`*S{IY`4NA6$9MhxnxxY0i18NF^82I2NM2l4os`33g-Nh77P8Ju(RS_SkSv*=(Gqw%+$#B~&jhDyiFmpL+(DLo#=mkqh5oTk#LA!*;=ISHi&bhorN&f<p4A`(;l_!sqdQPmK)Rl<nR1L3H'
    'e-1yWIx2fn&y;hZUZ4$N%iMk4uQzYmyj@c>knFi)T3;G`>Wxu4NY9*v$XUReMO)9^-RIPNafGEu<?2xp=G`MV?<0NeK+XXF?58hO|3T`(hFFW*LInx1*}ROdE6faYpf{#0NV6@a9w`p=sB1;etro9v(;4FU#)56myW)QqHwaY|ksnvwDOeME&x{~qfal|OA5X!(bIHz6'
    'o`kpxKDhd>^y<}T6r2e*jzdi1r>lu>1Rq?aoxK=zndJ#YLir*BJ}9b%dPJC_eN(qRc!i?#K?Ehqvi(%hV;dglgKmmm06yqF$p<YuA7p=Q&_fP{O8*r?VBtN^e9%31p2AylmD(!s!4&gBG?q~Yi_3G$P~4^I5aV0DK(A7%tyTy1$HwAk_YDdzBYgk+p8;e&g85|l`a|Nm'
    '`^RDfhH0*=`8<WsR(hWP+UFERBjn|<&C5h7nq+bX_Z$MNw~6hDq2aKna9h#r>eZ`H<AZZ==+a)3xt;bWZ(XSJp#d`p3a03?-{DCw$Ipvj6dXVMxa}g2pUcDttG=paxryHODjXok&jqY00RTv$pYk&R-^;>pP-h6gJ!KMpZ#zKw$#vpar-&`jx&IW*bTKtOF$N<wHEtiD'
    'RQN_#IYImoKl@-pdS=MR827PC)4Rf5&h1%sy-2cX!t1-VU(u{;`eIjZiwVCBmWl6t{@DOqlvp?O!FSZGhhIG`vKIuiU~xqPtg1kSMyN=u&0P~o+nDD<4G%cR<7fS^uC8v3ZIAFd1iVu|ciP3gFT(Uh9b~f~<}SI%g*8^S{Z#zSat>ssM^ceNs>%e1$TfO#u0iQA#K6=p'
    '1|NJg`aV@>^&khYC=jvq^hlOFF&;lxOOI=>(#1T`Q0koMuyTlM)2LaMQ@cSiqNAUU38o+d@$*vxe6UC-@u?}xFBLuIm~qc!1@W`<3R>LxM|eUC)K}tVJpshUsVEF-mJh@<p&t_Jr#iS5dVyX=ubc<Xu15ne)6}W-86`|#?8mr|&r`$X_~>n)e+Q{p-BP?Zj=yQHFTB|G'
    'nylO+`CdA}#^9Ud$5Q6Zgn_7rF_QN3p&u06@E$Izo5+}V6nfwT9}JD156=4{+M&=bQZW1^7WPmDrir%{%CN%EeZxt1^=0;tfi27jS=&w7NBCqc!AwYVOTLapot>}AGZyPdilA-`uLCT90#tq;@I0iJ*A6Ik1D<3dW_Rw&?X0P}a&$iNEzzfwGMVG?V`KWf|86);|DEjf'
    '$G|X+=<b8NK5*RRq-A_m$pQ5k6*P#A%nTDO1nnzQux-)4u0PAOYUupV{*8tM@}!}H7LuOzdi3Kd&?4pXH$ITn!&Kc417=Af{5SGZjUfj<XygdRlC&gf*><`Kg1JOzB3cUlISzHr8-lsZXDjdG_BgUKu&k|2amtu-u4V6VfG2_}Vgc{m)k3>3y+V4d^BuWlgjTkB`3N9@'
    ';4Y<K*$>moFs+RrqbY}rS8hj?k(bt$XiSqlnAhsJXl}1zQz!J9+j)gb-=shzq73^GypefSFb9S9nMH(mmnz?+mBR4*&OgAw6&qMmc_Wyg{8sNHhTl8B)OGL?n)h|09TU-yDTYy5S7LD%Ou^WuSYSiGYJ?X2n2r&>RI!T;1D&dDuBR%G-9d#-B{JFDl~xLB^Xq6**Kv>G'
    'faAgp<V;U{G1$e=KnTWzCyxesyO8wTXBfE3ja+#T9=oWW&hL6hUa*{x+%(HbadD*?Z!QH$1h9L|iJHY8v(~A2#%_nn%$v!?rDR|zIxjJOdbO(a!E46a8Adx6%s?qXB7ogv;dU%qXP0N}b_nfo6*>jy4fCchZwy{_d;B=<9w>Q)CT%b9lda`6_;$sGEd{&-c4omzC~3rF'
    'YMP?C#ka)c#qlFkpiQzpZ0I0+xWo<k6Bg-K=!-oLXK7a;4Et}e4(wrA4ttmnsl%o;;j!Q?swNlYmU!av*6|LW9Q;|pc?^~3B`PYG>3(qO9bIgQC*#*DJJj@U`(~mS?6q#gR(na4`Fi_#hw>-c&l#R<v&(x{0XA$0xWa$}k8LtKJ1O=)^TCGr2b3S*7?PzeO`97j-1I~@'
    ';73OQ8y{z=@&N3u0OJsVb}-bo0t)~6i(ks-f9~DuphKQo7_&b2c_UzH<`G2k08%Hwm^CLVZtgYbI`=sEH#!48GosHII<)+2XlEl$*>di2$`4ae2Kbx|4#4jz|JB>yr2GTVAmj;K1_9DB8Y>7>t#is2D%uD++q7%1)6HT}#omg_{j`$`-2f8-=xji@x7FbIb*t1YEz|Ow'
    'NNPC?us4w*Y-=S`Q{Et1>!pL&JTB8k@juXt)vyZ%@zO0Mwb}Ng63WefDM46=uTufh2D*$b%zbQrwqs`7pe2?OXqGYOo;VYF8q3+=^}f_Cm3gqN3;gCJ*_y1|$kJ-Ri%f^?E|LZ(l~1L^3k$EI=f7$HKCRzqeSz){=e;`?{gpSu5)^pomFw<MweW_c7w(m9?u9<*6#8aS'
    '_&(ZV8Em1jG*C}r3OUFR7EW#gA(hSd!aU~7d$FRh?xkm`bbFabQSJJh;&HhwUeZIxw!8${JoE;Yz%<l<A5N&fmA626|EP<*|2z6OkbWm~*w90_tUO=I)sy!ZmnG?DaAJ8DoVQN0>ZSF26@O)>IqHW=_4?r}yu87pU-|stb}_&A=#A0$@?vjazU|g4c`foQtNf=xTK{L4'
    'zx42>QGd`)A>LW2^~1@!#z4OXi4FQIU;1?HJI37~%-*@`2D(YSLgw_0sHd`(O1p#gWKDoR=B35_>9ew9k>s?BiVFQ$n+<Orge4uTY$wZLUjMBjzka~DdM4%V?s}KJ?U><6BYg_JC2CgpG|P3$uj)v@{dnjS+F`nFaTmKLw&?!?cl;9W=eIGZB}G+@uzf|mDhgXr`Y*u0'
    '#kBucwL2Hbc^A~yeFm5s?ghLE$a@L5Hz9mJGRj-ia89=F(r$n;&6NWlRa>EIcmLn!%ipy3MmP1{+*i20w#i%ASne+`^b~oD3f+b7Pk@z=;2(8Z8B*5-@|q_dr@Yw1AfB!*rD2Dw-qz}NIW7C$F2^Uq_k!QJ{76m=hlGFe&S#%F?zlShm8I=ggefU2{6*FZA*l?C6;3~H'
    'g<(otGw`<7kv*|`>xuvR8gVIcDF`rl&^NAWZZ_`ge_B-U6(nA!Ab~v08Q-ncvl!@OV1-!ipctPD-8(~4m{y&HPBGB=_Zi9`rcXVi;0&Nxn0`jVj!$Rkd}UzceQVTz<_Z6e|1|jg)_+p@C&3BmGt|K6H>ISgUsB!(yh}@uO=^B{Nj&aYJ5bV2dD|_+l<$#7>0(}I4?_9t'
    '-^5~l8H?4*i`Bq^y&hB$LdIev^yT)+(8HC-@w>AY>*7^1Ytxj*%25gqfnRt>qY0|bDgdF5Fz}Ur%LO^T3MvPN%-Vcq{Cv<&OT-D9tpbjJ8Q?4c&{;xpsTeGd=zMU|9bMoBU0+)w+TKA7nfehXJ3Eo8!RLcU4g>Nz?=12x(M3l|%IkO1&7rqfuiktbA6$Gx3_K<Bm5W5{'
    'R<tuRZS4Gu54)r#2r!ET2hA7q(IV+2ETnB@IKt<M@#Pna-aGd3dCGEFCJtv6-m+2wr2)Xh<r+zc0oGPPr5o@w0_66_#NO4b0~**rZb@=!#Z)LnX6B-?{5po4!CdQa<oUSq)Aze+<-5_GbFstB<06H-5@iA$)qc*SK7uYM<I87@mh1KN!6kILn)|s)z30N=GDzd)0Q=kM'
    ';JH&tO?PP?ku8o5VQ9g$NRW@u2Yp&3L4m9*MWK{co36Igo$+_%)6WMp&CSgk0uOWY8_*lJA3p!Mjn88t74T2B97OL!oMGbqjeK5UE<R6LW_U(?;Hb=fR&5WCQZx}tQ6v@MtCC!W+GdD~v|OF3h`kgYp+Fka_i8%CaGR;kepVSjA6$ZVULkJB&rJ+rvI3(5m9kL5fEG<s'
    'NYrK}MKi0NksN($YHeC4)R1Ge-S_P;YR=2Ma^Qnk(M@|_p}c45qWV&qr1slT>(O5V7V}J(@~KFf4*IQLpjY9_9r|Omcqg9^k`%;f=fG`R-YR#{lQKZ2a^AZ;JGf|Pbmxv~Zo2Dl?>cNhCv*E8{Qd-71l_@N{~)`|x7b**mG~dNU{cbIe<$;n>vOpHGLxBoo%oyXrkl`?'
    '^;yd6z&fWVR-oi|Zs&hFKE{(bzQd$v(RLbdjmkDMJi#=r^cFIA7@pd>$1!8k_&f6W#P3Ud_j3d)Ru5niLKeezfZYjbAi#S&cfP^#6W8N_<|NFV4eHVPb{==x%G#38&b^Q=P4&}z|3sg<Kw7MK<#~ps40@)|O+4yXzbn)1rmGL``V-B<V}`%u$0_XNxw95-@<uddc=@)k'
    'QNeT5?`pgogzL|*a67Dt<veqh>i|C}1(R<xJhknw@+DWWl=R)`2ly536a8Xg(XW|Iah^s2_mY>M^yb8?N_o1tH3L5bKDd6{^RgW*FwFDymm65b+{j<78);G#t=aoF*?w7kStHB%r+)#=<)$is!*aeDr0`Aj=XJ+rbEU_2>~Vbg7R;Ak#0#ce2cFo6FRrKajv5}@@dWp3'
    'DY{@_RVd*eZ{wb|0dD5~x~u4B@itkqt7HDkHYynkdawfbar#SkBIRN1BuKy23lI~TMiJ!X59yDgfxpw#*<^@9(U!vWP10}`dp6iaEBFwMJ{dk;7x~k*Rl0qiPj_LxTeJ5^I%-?Unp*25{bbXW9^Y#u7lvdUK;Nq|QKo)eENkODS;)}$!M1H%bv`(KKK#ycZYR{^YD3Jk'
    '#!WgSHo@XZOYy*F-U_@j!uxf389g;@7elC#ENT7t*032JnE}<3c-rl3q`kW#$YUEg+y<<5Zs4QS4OH3!*z5%8Tx&sH-80t`hv=tZrdvW;%9!1@?Z-NWvGH8xb8J;K5Pwac{QLv4j)`M^J%g7x|JjiHEFUXIU%O2SpRd4?&YF+O;}oRYc0QMemns<<KczNjZu=%xYI{Xf'
    '2xcY)f+@xIN#mTlF2rS)(bCZskv3_wI3{1BA8l$+Zriqv2XAHGSlKduQlSgn&cxUi9#3Y|#a}Quk+|K(hd;c3bLj%<aWrQitqZm2hdi87l+e@v@(&j;Ymq|nv^*K&+!ExC4}FulOF!x2?T(A_STE#!ocA|2>F4IFBW)ps&PmQg>*pM%0S=-wzPHX<leDNpX{U4NN6|-X'
    'a{MITlw;~O%;6A(FmELc+C<`lxetBK{|$s(eho(BmH)w<=qaM3RO>J$YHI6w1GA;@M-^W<;evjQtmQqd*LlL`UrXn!xq3rv&!!Y-eBW2g!w&IUe&giUM&HTIP`yBRVVo>|yFuCWSc)d0fdymR6MRm+juYtUOgOlAZ@s!>+cwXKmg<k``x~Fs4w`6EVKQ4jwDcrg^%d@P'
    '=p!M%bLUPa4y{l=zTRRF{$ow_u|D*Xu^+N1?EpmF)MteVRL)%+*aWHf83$w(cv}FNG&~V?11|0WnEIAnuIlLn{~^54-2BAY{>Imj@eFXzUPSefB>Gy&vhVO96|C)jj;hOg@1`e<ddud$U({>+_5Pw>W45uVmtqdU9aO|$9*n`VuRGs{x;Q)Gik(oXa_7Nrz}v?Fe_!JO'
    '6gC0!1_AUsL#-E(9|IT#fFcYo&wN#AugU78Sk`<X#+m;HjStiKLlPr@TrwxA?tMcvs(;(@9s2h}w{cj$SQR-w?_QsiF}PqOpuB}4Jiuwr1Jf5}WxVPh8u%<0<p5j90p74hY0M3%ZXe(;Kd$xYV){XIy!nZ775<N)PS>B^XAAt;8+sOrYdcLDwrX3!S?-3zS+P=IW&zHB'
    'c6rD+QWz#nxAhPev>1n}yq=DcPo_=0xl%jzC?@7U*dF_yR^ISz96x@d7kPi<Fy*z<U&(d?5puyWt)a5tkjpU#v+91ZnhN~CF1x@MezV{jbH^du_l=2`ygk&{Xz1q;Jyc$|yXkJC$FBQYKEmT2MJX~3RqdAZ!@kPKTIW;N?j5v8IzB`r6l|eEgo3o+m`G6A-m;16UGA!S'
    '=kLhA-#CI1*wMLN*I)M{=J>r@1P;Tn?u9MJ1n+ykNPmM;)WJ&S|E-0_QgX&D$F2{DTRiZCX~$$Spte`PEYD3EWZ3=jTqx;WjlQs3)hz0}KhOeiab5vLsOc#c(Akw*AoJAGxK+)%pSgAJhf>ckG}jBWx?``X?WH{4Yu3*%PMu^Bf1hF!m8k`rRAW@z7+G~a_}4KxPurn{'
    '%ihOS1{yJ`yp7Q*U@}yJ=;+{>+hVol7Ab&{%4I3})9;wnelUeOBI90tF-hMNS(>7K?+WtjpB%tO>{7CO_biN#Hrz*Jd5xb4w_VN&sdOexyZxsQb@S^=ulfg&Q~YKSD(8oPB-}ZhM@#<>=I^QwDblDqN)n`2bh%002Lqw5PjhJ`46u(9S7}1!$*H@4*c+{nwDrXg4<rXF'
    '`rSK^V$RnbhP&||rYEWPY+=o{{bnWSjtBeIUNt3uIj!=+{aFm;4Di?VO;Xd2_}+$SyV^+k2~3OrDUoh^^pD$2d}~Xp8_CzM?(57s)pLJv%fFp>U#^5FshZLe6FH?Xee1Of=WsGlCWYrh89F<-*GUCK6A5&+fEAHc!+l+<7C%lw{_UfIUsIcFc%ICP_{V+M3O1x?4Gzxa'
    '@Q_&xy(F#GDz$ydxJk)*_C2_09~5REf*Dh)w43aMa9UMin1z5FKI|YC>#v}k1(|L>mt=#ZIL7mzE!>~N{rXlT;^(W!_WeX$)PpaFdIH^4mW+nUo>34<YM4Ir81QW_!UcL2-VEu{AJZF{>O%Z{0->xpK~@2Xrg3|7eT280J`wDD)$HqqoLDz)0qh3iUNqe9O3A)duoa_#'
    '@hIS!u8J2NY#7;ie<SohU%(PYa4}i?@9EPb6X)h)`T}$-?XU<<^i++?-c+ES3ex8|r~vWv=OSn##-AYmkHTKFBx^u0z)`<V3npamXbE25fjIL6nd4^zXWA8TW<(HR%pnvl9R`G&LY};w9P*S6Q^*r}r7rqCJ?HhRb?ahGVnUu%F!PGB_!-3`=4?fUtfxT~B&R#5Oo*(z'
    'WMCI)zf8;Y(3P#6jiDgB<Q^%Mh@wADpHT$(-~z<c`sU6Er!OI5tRCgr<%1Zp>p8iWdmcSf97to<Z5sM(5iqH?T(FnCsS?p8wj<#E2VJsYEFNQlRa8{W;okW44VETu7osWUp8`F6fZN2W3HXUOR50r-5&UFh0V00hjOI$jUJ>>Uk#8u}N@a<_eySR-9GwwuGpc;vt?d%q'
    'F>Tc;bl9HL0c>GedYO1bbQpJor(9Mu_8p?=6m6lyv@(e|*t4i<&8e+anhj(cVksz=+C!hOQ#oskGln_E*3J_XNU@$n2+l>id*(z8zn+p2OrkJ0L{(X}n?-$yiiGF}=(l<SR~fBB<stnsols6iI2}WXzEUJvpOX|7YLa|!;Wwik({l_y91PQy(dm53CUls#P<j|@#CfT0'
    'zTEw4GCE9w%(-szF(HX0IT@mzk6zql<gYTSS;NLIUU>R9>S_7><N7Q_N2T`tSc*3p)8~4q79(G%^ze2rR>E#h(<EQU=%n&obckHpfOfx<;<WO%F@0Xbf(r9@Zh$DjED-8er?BK>?a{DRIHO^-84W9`b;>(>>c*Y$kDQek4WELUH4;jaCP2b0c5J)H#;&&@w_qv@Ip<+A'
    'JS@%sl+L|f>{zRWNhV*`ckHX`NED?_<{0e8tSbqA)ej9G<*D3`&Vvsb)m~n4@pttP7<yuv1+g?Htx6NEoW#*hu3Rv)LP_$tTBHrE&kIlPZRS7<qx$y_oa@KKEaYg5KNOJI=9@W{zjPvXL*mp83uk$hvH&k#$j!-9xM5#*dMpt{{4=U&_*|?tt3A+X&0P&G<$Qi$7KW}|'
    'h(Qc4nyrauD>+YQj1Sfj&pWr%5zMWMrqv-T<IMlUvEAaJ*eSA;S%fs}Hr9Y;=%Yd9ugqADqnZN-;4SF$0y<C4IHcH5g6*~uvLr!LrA!b#?c4`}ckxbWCy%V3KNB1Um=m46B?-F|@K+waAx*|uww|WW;N$WpGDKjo*B%$nlFSUvk>|1Kp9=FN73kj)vw^K*x8-Hi9MCh!'
    '!!)Bt`DKkVZl5`xBJXQ=j!ONq6gR>4#wI>D(o-TTIc=j8w&7x282ix6Wti4H-c9!%Yi@po=cs%7d@^x6zSr&=HT0n!OYa!*l~~i}bP%oK4UtQ9b+hTG!inGU$2$=ZC_(Mf>*DS_Mf*8%J`zpg4u{ZTOaCGC{Ek*K9xDh_X-iQfy(pL0+j`064tU7x)b)8rP0jB46R|3X'
    '@d(yu&WH91K}CC-f1)Qo5P#Z8@9Nna@qft1=O56&W-1*V|Ac64%b}qA9E_?l`jb1;^d%K?=KVTahUIAFy^Tr?iodJXH#wx}ProPI#6h*gb(kil`O|Jq-%9A>9Sac8DZ|xASH%3LnD$4y<O=<B`rDhEpJY|$;GR=)I2{;wL*rj7OQ5D?AD+m~<XsJ0V&Y?jH=O!@9a)r|'
    'pCaE~oXkt%0XqiJWgA5BYf2Z-=_Ox0<FNKW8f`*AY#)gu%1U8XSdwuE#u|8aVXWS)XuqV(=JLKe)aAa1M{3*P1bGi5#=)kdxXGLi{>89%#3nSjk8>C3bB@V3@h;ag$iNgw?drp%>$644Iw_h{d#swXGF3JLN8;<o5{$I4EouTF-mr4eVb8$Q7bat2@(u=ijcQ}5retJ8'
    'EO(Et&*#H4<S8O-fI0E6)E*X|FaP}iu%FWHjh-MEoUpQbhL*&cTSgd?r+10I9s1V(v@2Pk{p8iul%zJ=HFFjnpbOx4^p77|v9LNVoRb>p<^OR3q#EpC?>DW&5rV<#R&{+|Fs{#N#~}Q6&6+{XBwe6??D8o%Ukb6iyhGJ<aE1-M)Id>O!=YY7ti4hwnj7;DeZG=+g83kZ'
    'O;rJZVibx%I$76#s_m(5F{o}|6GHl6W8^Q>qu<f(-2>~^ssGEP<4xh*SYq+a1)Nx>u`wPc@3R#$h4c-F>3SAr){%#JL;o<3m8YEbxr(oR-E%yUb4*jx`t}dan#UjJB-l3N`5@;<anRv~V2tYV=N+Z6xxK;B3%nVHKR87tJ?JRR#I{SJVXwAN)aS*-9}sWw(N2!ddB#vt'
    'v5Yl1#-Roawk$a=W+VG@J<>xgF&22(_;k*dnD9K8*04U;Q}lQ=Vb+}XtUZme6kt#1Y5xs5heXafS=*_G5vSCSpoO9oBB82;(uUyHmwQpvn|Xa*=7K(F-Dc6Rj<`nUk{k<JAdIpKWk2GLP-eA~VC&sVvu@x%>cOTigA`}~HL-4?Xa5hZQ!6h')
