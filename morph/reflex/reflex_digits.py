"""Read a number from a small image: the score that a game shows itself. While practising that is
the measure, and no Claude has to look after every round.

Only digits, no writing: what stands out from the background is split into characters, brought onto
a small grid and compared with painted digits (DIGITS, twelve cuts, painted with free fonts). If in
doubt it says nothing: a wrong number steers the practising in the wrong direction, a missing one
only costs one reading. That is why every digit has to win clearly, all have to stand in one row at
the same height, and if it finds two ways to read it, none holds. It learns an unfamiliar font from
what Claude read in the image (learn).
"""

from __future__ import annotations

import base64
import functools
import zlib
from collections.abc import Iterator
from typing import Any

ROWS, COLUMNS = 14, 10  # the grid
# this similar the best digit has to be, and by this much more similar than the next other one
SURE, CLEAR = 0.76, 0.05
# no digit can be read that is smaller; if it is larger, it is no display
MIN_HEIGHT, MAX_WIDTH, MAX_HEIGHT = 7, 700, 160


@functools.lru_cache(maxsize=512)
def _weights(pixels: int, bins: int) -> Any:
    """m bins over n pixels: which share of each pixel belongs in which bin."""
    import numpy as np

    start, end = (
        np.arange(bins)[:, None] * pixels / bins,
        np.arange(1, bins + 1)[:, None] * pixels / bins,
    )
    weights = np.clip(
        np.minimum(end, np.arange(1, pixels + 1)) - np.maximum(start, np.arange(pixels)), 0, None
    )
    return weights / weights.sum(axis=1, keepdims=True)


def grid(piece: Any) -> Any:
    """A character (0 to 1 per pixel) on the grid, without its mean and scaled to length one: then
    the product with another is their similarity.
    """
    values = (_weights(piece.shape[0], ROWS) @ piece @ _weights(piece.shape[1], COLUMNS).T).ravel()
    values = values - values.mean()
    return values / max(float((values * values).sum()) ** 0.5, 1e-6)


@functools.lru_cache(maxsize=1)
def _templates() -> tuple:
    """(character, width by height, grid) of the painted digits and of a few letters that are
    none.
    """
    import numpy as np

    raw = zlib.decompress(base64.b85decode(DIGITS))
    size = 2 + ROWS * COLUMNS // 2
    names, widths, found = [], [], []
    for i in range(0, len(raw), size):
        nibbles = np.frombuffer(raw[i + 2 : i + size], np.uint8)
        values = np.stack([nibbles >> 4, nibbles & 15], axis=1).ravel().astype(float)
        values -= values.mean()
        names.append(chr(raw[i]))
        widths.append(raw[i + 1] / 100)
        found.append(values / max(float((values * values).sum()) ** 0.5, 1e-6))
    return names, np.array(widths), np.array(found)


def _parts(mask: Any, without_rim: bool = False) -> Any:
    """What hangs together, as boxes (top, bottom, left, right).

    without_rim: instead the same mask without anything that touches the rim of the image.
    """
    import numpy as np

    padded = np.zeros((mask.shape[0], mask.shape[1] + 2), np.int8)
    padded[:, 1:-1] = mask
    steps = np.diff(padded, axis=1)
    (row_numbers, start), (_, end) = np.nonzero(steps == 1), np.nonzero(steps == -1)
    count = len(row_numbers)
    if not count or count > 4000:
        return mask & False if without_rim else []
    rows, lefts, rights, parent = (
        row_numbers.tolist(),
        start.tolist(),
        end.tolist(),
        list(range(count)),
    )

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    before_ = 0
    for i in range(count):
        while (
            rows[before_] < rows[i] - 1
            or rows[before_] == rows[i] - 1
            and rights[before_] < lefts[i]
        ):
            before_ += 1
        other = before_
        while other < i and rows[other] == rows[i] - 1 and lefts[other] <= rights[i]:
            one, another = root(other), root(i)
            parent[max(one, another)] = min(one, another)
            other += 1
    boxes: dict[int, list[int]] = {}
    for i in range(count):
        box = boxes.setdefault(root(i), [rows[i], rows[i] + 1, lefts[i], rights[i]])
        box[1], box[2], box[3] = (
            max(box[1], rows[i] + 1),
            min(box[2], lefts[i]),
            max(box[3], rights[i]),
        )
    if without_rim:
        inner, (height, width) = mask.copy(), mask.shape
        rim_roots = {
            root_
            for root_, (top, bottom, left, right) in boxes.items()
            if top == 0 or bottom == height or left == 0 or right == width
        }
        for i in range(count):
            if root(i) in rim_roots:
                inner[rows[i], lefts[i] : rights[i]] = False
        return inner
    return [tuple(box) for box in boxes.values()]


def _masks(image: Any) -> Iterator:
    """What the writing could consist of, each as an image from 0 to 1: what is lighter than the
    background, what is darker, and every colour that occurs often (writing over a moving field).
    """
    import numpy as np

    pixels = image.astype(float)
    brightness = pixels @ (0.3, 0.59, 0.11)
    coarse = (image >> 5).astype(np.int32) @ (64, 8, 1)
    counts = np.bincount(coarse.ravel(), minlength=512)
    ground = float(np.median(brightness[coarse == counts.argmax()]))
    upper, lower = float(np.percentile(brightness, 99.5)), float(np.percentile(brightness, 0.5))
    if upper - ground > 50:
        yield np.clip((brightness - ground) / (upper - ground), 0, 1)
    if ground - lower > 50:
        yield np.clip((ground - brightness) / (ground - lower), 0, 1)
    for soft in (
        [np.clip((brightness - lower) / (ground - lower), 0, 1)] if ground - lower > 50 else []
    ) + ([np.clip((upper - brightness) / (upper - ground), 0, 1)] if upper - ground > 50 else []):
        # writing with an outline: what the outline encloses, even if it has the same colour as the
        # background
        yield np.where(_parts(soft > 0.5, without_rim=True), soft, 0.0)
    for k in np.argsort(-counts)[1:5]:
        if counts[k] >= 0.02 * coarse.size:
            colour = np.median(pixels[coarse == k], axis=0)
            yield np.clip(1 - np.abs(pixels - colour).max(axis=2) / 90, 0, 1)


def _rows(soft: Any, learned: Any) -> Iterator[list]:
    """Every row of characters of the same height, the highest first: [(character or "?", box, how
    similar)], from left to right; dots and commas as ".". Digits are as high as capital letters,
    so the number is in one of the highest rows; what touches the rim at the top or bottom is a
    line and no character.
    """
    import numpy as np

    bottom_rim = soft.shape[0]
    boxes = [box for box in _parts(soft > 0.5) if box[1] - box[0] >= 2 or box[3] - box[2] >= 2]
    # the hole in a zero is no character
    boxes = [
        box
        for box in boxes
        if not any(
            box is not other
            and other[0] < box[0]
            and box[1] < other[1]
            and other[2] < box[2]
            and box[3] < other[3]
            for other in boxes
        )
    ]
    parts, lines = (
        [box for box in boxes if box[0] > 0 and box[1] < bottom_rim],
        [box for box in boxes if box[0] == 0 or box[1] == bottom_rim],
    )
    tall = [
        box
        for box in parts
        if MIN_HEIGHT <= box[1] - box[0] <= MAX_HEIGHT
        and box[3] - box[2] <= 1.3 * (box[1] - box[0])
    ]
    if not tall or len(parts) > 80:
        return
    names, widths, templates = _templates()
    if learned:
        names, widths, templates = (
            [*names, *(entry[0] for entry in learned)],
            np.concatenate([widths, [entry[1] for entry in learned]]),
            np.vstack([templates, *(entry[2] for entry in learned)]),
        )
    open_, tallest = (
        sorted(tall, key=lambda box: box[0] - box[1]),
        max(box[1] - box[0] for box in tall),
    )
    while open_ and open_[0][1] - open_[0][0] >= 0.7 * tallest:
        row_top, row_bottom = open_[0][:2]
        play = max(1.5, 0.1 * (row_bottom - row_top))
        row = {
            box
            for box in open_
            if abs(box[0] - row_top) <= play and abs(box[1] - row_bottom) <= play
        }
        open_ = [box for box in open_ if box not in row]
        height, lowest = row_bottom - row_top, max(box[1] for box in row)
        # maybe a digit sticks to it
        characters = [("?", box, 0.0) for box in lines if box[0] < lowest and box[1] > row_top]
        for box in parts:
            top, bottom, left, right = box
            # a crumb from the edge of the writing, or a remainder below or between two digits
            if (
                max(bottom - top, right - left) < 0.09 * height
                or box not in row
                and sum(max(min(right, other[3]) - max(left, other[2]), 0) for other in row)
                >= 0.4 * (right - left)
            ):
                continue
            if box in row:
                piece = soft[top:bottom, left:right]
                if (right - left) < 0.36 * (bottom - top) and piece.mean() > 0.78:  # a stroke
                    characters.append(("1", box, 0.9))
                    continue
                similarity = templates @ grid(piece) - 0.3 * np.abs(
                    np.log((right - left) / (bottom - top) / widths)
                )
                i = int(similarity.argmax())
                second = max(
                    (
                        float(value)
                        for name, value in zip(names, similarity, strict=False)
                        if name != names[i]
                    ),
                    default=0.0,
                )
                characters.append(
                    (
                        names[i]
                        if names[i].isdigit()
                        and similarity[i] >= SURE
                        and similarity[i] - second >= CLEAR
                        else "?",
                        box,
                        float(similarity[i]),
                    )
                )
            elif (
                bottom - top <= 0.5 * height
                and right - left <= 0.42 * height
                and lowest - 0.35 * height < bottom
                and top >= lowest - 0.35 * height
            ):
                characters.append((".", box, 1.0))
            # something else in the same row: a small letter, a colon, a dash
            elif (
                bottom - top > 0.3 * height
                and bottom > lowest - 1.1 * height
                and top < lowest - 0.1 * height
            ):
                characters.append(("?", box, 0.0))
        yield sorted(characters, key=lambda other: other[1][2])


def _number(characters: Any) -> tuple[str, float, float] | None:
    """(digits, value, the least certain digit) of the last word of the row if it is a number.

    Something may stand before it ("Punkte: 745"), nothing after it: then its end might be missing.
    """
    if not characters:
        return None
    while len(characters) > 1 and characters[-1][0] == ".":
        characters = characters[:-1]
    height, word = max(box[1] - box[0] for _, box, _ in characters), [characters[-1]]
    for character in reversed(characters[:-1]):
        if word[0][1][2] - character[1][3] > 0.6 * height:
            break
        word.insert(0, character)
    while word[0][0] == "." and len(word) > 1:
        word = word[1:]
    text = "".join(character for character, _, _ in word)
    # nothing but strokes among what cannot be read are no ones
    if (
        "?" in text
        or not text[0].isdigit()
        or not text[-1].isdigit()
        or set(text) == {"1"}
        and any(character == "?" for character, _, _ in characters)
    ):
        return None
    parts = text.split(".")
    if not all(parts):
        return None
    # 1,234 and 1.234: thousands
    is_whole = len(parts) == 1 or all(len(part) == 3 for part in parts[1:]) and len(parts[0]) <= 3
    if not is_whole and len(parts) > 2:
        return None
    return (
        "".join(parts),
        float("".join(parts)) if is_whole else float(f"{parts[0]}.{parts[1]}"),
        min(similarity for character, _, similarity in word if character != "."),
    )


def _length(characters: Any) -> int:
    """How many characters the last word of this row has, readable or not."""
    characters = [box for character, box, _ in characters if character != "."]
    if not characters:
        return 0
    count, height = 1, max(box[1] - box[0] for box in characters)
    for before, box in zip(characters[-2::-1], characters[:0:-1], strict=False):
        if box[2] - before[3] > 0.6 * height:
            break
        count += 1
    return count


def read(image: Any, learned: Any = ()) -> float | None:
    """The one number that is in it; None if there is none, several or no certain one."""
    if (
        image is None
        or image.ndim != 3
        or min(image.shape[:2]) < MIN_HEIGHT
        or image.shape[1] > MAX_WIDTH
        or image.shape[0] > 2 * MAX_HEIGHT
    ):
        return None
    readings: dict[Any, Any] = {}
    longest = 0
    for soft in _masks(image):
        for row in _rows(soft, learned):
            longest = max(longest, _length(row))
            if (number := _number(row)) is not None:
                readings[number[:2]] = max(readings.get(number[:2], 0.0), number[2])
                break
    if len(readings) != 1:  # none, or the same writing once like this and once different
        return None
    ((digits, value),) = readings
    # looked at differently there are more characters: then it is only a fragment
    return (
        value
        if len(digits) >= longest
        or len(digits) > 2
        and value == int(value)
        and len(digits) >= 0.6 * longest
        else None
    )


def learn(image: Any, value: float) -> list[tuple]:
    """Claude read this number here, and its own reading was uncertain: this is what its digits look
    like in this font. [] if there are not exactly as many characters.
    """
    digits = f"{value:g}".replace("-", "").replace(".", "")
    if image is None or "e" in digits:
        return []
    for soft in _masks(image):
        boxes = [(box, name) for name, box, _ in next(_rows(soft, ()), []) if name != "."]
        if len(boxes) == len(digits):
            return [
                (
                    digit,
                    max((box[3] - box[2]) / (box[1] - box[0]), 0.05),
                    grid(soft[box[0] : box[1], box[2] : box[3]]),
                )
                for digit, (box, _) in zip(digits, boxes, strict=False)
            ]
    return []


DIGITS = (
    "c-ozO34B!5+4pm2CbMPvZmg{WS;n+|TWd{*)dk255>RBx6b*G{Vqc-I%-E{Y*UH3h(xOagzrHnAn4vq^I>9a~Ad^^^Vv!-yT2Ycq5?Lh4+>&KxGRr;R|G7zkQWw6)pMUS2bMCq4Jm)#j^Zd_wuFiRMWBe7e<Q`QTtJ<k_DCj5iXv|55oGKFuK}4z!`Yjh^xk{?C1C{m1"
    "=q5BUb@mSx;U@7OV4kG9iT;1!_GYoQIU?{kZSD<<c*h~0e?aNEhiFO$uQq9byc{4u1qikiS#u7e&`VrFCPQos(OfQ453F0aj++tFtFPXty(Vwk`a`7+9WP0u)I18XCFxT$LfgqFMrHc^ibw~3v+!Fa9;HEZqRr9VZ-1z^J){i$nr2*$M+9D0t2#(}H|ij351`r)*hNu?"
    "c?eM11b9XU#5+6H&Ru)=s(aBGs+@$GE-!j@$opDDL%p{NKaIh!Ryha-8Ru2k%#8MO_qZzt?uw-9LwEAfa$A2Uwy*EX{fcJIr}OspH%YNQ>)Z1aL~?By)k5xbWQr{o#~o__s!+SyM%I+#$5cf;B;^8rGG@!#$(}Ul9*u3M#qrnZl6flnlWS;bc$fuOHVE*w0Ae1zm1S*b"
    "kyV~xf%7XAOjTZ%=KyadS2w>EL%4LF^tgCOF3B`R+XG>;r9vJur2~y*NtGO(wzf@*h>SdCv@Y~g1X`2Ul?Wh-2&!bN@mQ~6Q~ZGAGPD!_BbBBfQ0haCRN8||mLw)VFT+<_w4O?|>ePxiG~;gV4>^)9$V+o4M<k*^OXY7L%Q_}?_1{DDZX`)p7w93`Uqla!9@vlBn}Gp7"
    "PDhFM(9>iXA)jm>p6>PJLkQvWU$4I7kk?73q0M;m*t>vT^Ov%mzim+Vtk()K;)}eE_&LIp*@=It|"
    "0L+QdVyZ0U<8#7%3s%OXdw5<0yk@8PCVMsaKFId=`^^ursfJRO^H=?b<58z)u9=Gx;`(we5{?{u3Psg4~<TPduwXuap|"
    "D=UR~W+&Mf^`xM~S2*uD>gY)wr~7q_Ej"
    ">+0&dKC+$;i<ja*)x8-qbU8D0@%xl9bh#;m3(B$z30`YiR+>yT^g3gTJ1Iln4uCl;<JmwPz?xoC&5MivQ`p+v{Dj`+r8f!>nK7AU7nws;6ip7%vOwZ_dNPps7QG!vxXu|2BnrRY8c5ilZVV($symR7;uJ{Gd<GhaWmgNVf`}Lb<j})NCgcQEwE%2G07C{qAt#`!1z;Nn"
    "82SJdQUH}A!xqDXdDjj&MDvqsFQ#%z24E5ZBZDO;rhRs8k~`iA)"
    "%Xg1=;SjjU&?hT*YNl#L?<aMx{#B>joU661xZ+G(MXx%*&|$KfLOZqfU^B8;t_x$bL};{8Z|"
    "V;8ybk%I{jx*x0t6tcDBF<qbr8>o((jSEm4wP7i*Os7XOe}T+hpF^9GFZ-C8#pM~a%ra>Bl!3R?1p"
    "sLC%T$;TG<_ZUm@F`}wlhlvWe9>RbIV2(_fZJ2wRzIxYTDhku{RMkpP(vm}TH$B*4sFnZsk9p<JmmjqhdAe`6=ihT^PJ!*0tz|{#SDT7zO&|F4H%K|R?I5WR%P8$5Q}Vi7*1t{k+MW%vx#vh(ePPp(b-&kf!jL#X`)Ttag~=7BMhfmHkMzL^IV|13gMb@dZdxnbTcvl%"
    "IBbSZ+<CpH6Qk{{Z6xckeUPfchCbTupg<k0X=!IW_uM^UG(HY)`HJbO_^VW|"
    "b&2rgdD7Amb_Tke8lW5A=+veNty2X40vW(1OKKNu7q09g^pdneRBBxb)"
    "wsLg^W?47+@NwAoV!X^j7t27QhAtGs-b$AN(Eh3+2$*8hL{5$$j2+mo^5zhp>GXr{NbwW=yJGulR6;$rAc{N"
    "kFSyPl5lQPUspv%MW=3^G<e@fxe1Co*`KhBD^1DgJZe-2)FgdT>APq3#bkI40Yz!<{yOquPKyIW#d2I|"
    "@gp^%M9mcxU{CbPaNF!SFOSpV^UEndTZk>{fvHPUY9kpnxNK6nRQX7_vs&-(zkpN>So&6+ELlffifp9#+#?(SVdCP594Kx^^bx0J?*oiVJt}`Wb@wAb-VnBZ"
    "kkS$XRhzf#rP4Hc{niAzoaSMwa^wNzvw<~t(beb0{cc}C9d7X*Hl+_i(9fLkIVo_$CzJ1N!SC8JNqI+(zqdNtqGBqOkcA<uPwxN&`{1}*50@N2QoN>TV5P`82c(5=;?mRL8<#!Vc-}rueMQk!HU9PmpHs6Co672_atxrhGqipp-0PIk4LSw;Fy-;DtFNwJeMZ4)pm5+3"
    "<HvoOM;j>bMOEDAfu2h7vjk1Uy3pW->{{?m!)C2g#1F>}yZhYD4=&gT2@Lq4{>idd%I~%gVTBvgFs}4WF&umC{qP5c2QfyoXyOh*qoqD#gG%(7AUai*fqFTYA)I;zYe)!xnRrwk42)7B6&WE{R>6b{b%@HxfNwPv)MoW6dS(4Fy@9C<A5z7BgxY}q#{lplX9ZvXmN?p="
    "@bc4P+Lc$m82>Z3BihvG9~Y@_qw8#iBMb_>vQ_jTq|@9qS-ekD6anU!1%hA&zI4o$>M;Gv%l5&4`EcEP*Y_V1>60dXlxE(52O>}ydPWs+?w?Y)Z6AB&pvc^Rhsbaf9S<qF=j0j7v0h=U4JyDU0Iohj>_Oql%S{rV(h>N|U<*LK=5p~(aq_RB;alQ2x+m3P=Ar;cIAf4r"
    "x9*X^Fk6DrC%#7fn?Eq1h>-=dNgr!K==}kIh~~84Jca-Zf7=)B)Ba4e7Ss7k|"
    "3(9ZHCQVC^wpPqJgDd};%7CjW}IBJM`-h7X_2DZoPrgsg;M0ry0mL!NefC_K$u>oORhfERaiZifTSi^S)"
    "efmaK}{3@`$84njdDVLu1NBJ^BTmq*#hQ0qoeNR~vpW4mhg$wUJznG8#)z"
    "AQMSaaI{+cf!bkIL=L5UMMo@&0&xOLgy(9tSf(bHspaW0as!twmcBLc3o5}6o?v#N=vEM{BvCz>K`ax>Mbn>CHLk9i6fJ`I+2KXkq}cH6Rd<ONmk?RUmpFcQ&eiFhCAUs#boEf#5Q1^*Xv_^xpgN`-g!r5QbNFn0s;WAQ4MHynaurmr9I|NZCivi`;Da90-UCdPR1b^i"
    "?BT&?@j`P<*XKDms0bI-=O0wtFrSsl365lAjVxn36v6Ve<0mN+X6^=o#~}W>9L}kK<#3r@)"
    "AZSx{?};33qMfW9OHb@!cEvx%m>@Z#eDG7E21y)5<f}84D78ZXEZzpeb)"
    "Xe&sfNFi5YY;?1AUBbOS2u0lP?%!3Px?d{B{}aR8KfTnzl6xmn%Ht4}@!Gw1ST?63U?_+Tyb"
    "t}%ESd=Ld$=VjN-jP)?vN>31ABZE0R4`FvQ{=&~h_^~eSPc&;TU8wXon$$h(_p>zQ0F#iI6Z#Bi*yq;XTNQdAI%~<m*z5BpvClVXE^x%OE%zu0@J;ap@+H;dtFGZ89(+Cv*0rCd>xUHBRa!ZsFB_WRiHc`}lP4$mAWy`lb9Fvg3S!p*-e^xT?aQE3R_23i+N2QVe9;6S"
    "%m@xObikZhvdjnHH*8{ko@>~I;Z=eUHi9aa4xy4|6iX*Biz~Ah^<$OQrdGVDnqt}?;^2cuT`LmcgWmSS=bzHt)"
    "_ns%qIpXYabpfGyd(?$hDBJu4xH9o1N8{W$B7W0kr7MFX&I^THZmV<Eq`_OohQ8TjR`mdL%NG&*!i=`yj%OT6g%*MlAnfG@wShTn3Q_fG|vR+w|arM"
    "Tc1Ew#$yl0^ad8p9^-L8g`@=sNvFZBC;8xgb#>RAS?V0;JL7zC4x4yQWj=W7-DB`w@IfveR+$f;S^BSVmHX5boC&wqEEu<NtLj#WkFLkC_)6%)lq4Y1nBzs2qhJ%|tWe)vpp7?@;3&i^Fq4{$na{B%<#<B@PelEI%Ap*q_mXPnjP#$v3y_cQ2bV5{(&r0pkjmA}5n2<?"
    "{ES|RW@;;jqnW~n{n3ndZ&Ne_)re+5YofXn_%K-JhC!E9kzg2L2zmgOt$_1~0p}bC$f2o#s*QmBUVv#7fDi}ZWhfLLtS{}aIv?zTz)I49JPlxC`B|9{26aB@ALD}`#dw!5Qib*i#Ty>aAo`SIZiI9J{{+OG@rK7z?EUL0UOZ<QRSf+c(gr<%%2t4F1YpcwyX15}$SVGy"
    "L7hu+!Ze*Vfa>MgX=I@twp1zjV25rnRxDy06OW)$+UqAvqP&Idg9Y7G)M_0jSEDgS0XHvJ8Q~e0t&bOQ)w)4m)"
    "ce^aH;z%OuP#5%yz+0nhXd|NuWz6V`oJg0i<7m}#I%vB1qZJkD!*;(_f8Z(bpLaQ@;A*t)@qLy_l2!FiZz-M|"
    "J9pd4cyn&R)rB7g7O#cN7(1{P+;DB"
    "U^CCb0Gc&k-Apdb{MynzFw}u7J|IxNpc7A&wYZu<|3Les{_B@SIq(K~v<=%qY+DdwVvwQfu%?wedd7P$=@jPU<a|"
    "qQ-X{33D)7OUi{?pl5)*vTkd^N2?97#jfzDj$FT8E*fQaEM%zRali*AuN=c>U6bEe&W^S0i4IdjPPX>ji93*sgvp42K6@=6WUV$m=`2A(fz3?lXL"
    "K;AY4(e~{9yEXb&{1?ru>gd9*R|&*UG!~@fxkKI-%Hz#HsXul_MMaz!p{5`*S{IY`4NA6$9MhxnxxY0i18NF^82I2NM2l4os`33g-Nh77P8Ju(RS_SkSv*=(Gqw%+$#B~&jhDyiFmpL+(DLo#=mkqh5oTk#LA!*;=ISHi&bhorN&f<p4A`(;l_!sqdQPmK)Rl<nR1L3H"
    "e-1yWIx2fn&y;hZUZ4$N%iMk4uQzYmyj@c>knFi)T3;G`>Wxu4NY9*v$XUReMO)"
    "9^-RIPNafGEu<?2xp=G`MV?<0NeK+XXF?58hO|3T`(hFFW*LInx1*}ROdE6faYpf{#0NV6@a9w`p=sB1;etro9v(;4FU#)56myW)QqHwaY|ksnvwDOeME&x{~qfal|OA5X!(bIHz6"
    "o`kpxKDhd>^y<}T6r2e*jzdi1r>lu>1Rq?aoxK=zndJ#YLir*BJ}9b%dPJC_eN(qRc!i?#K?Ehqvi(%hV;dglgKmmm06yqF$p<YuA7p=Q&_fP{O8*r?VBtN^e9%31p2AylmD(!s!4&gBG?q~Yi_3G$P~4^I5aV0DK(A7%tyTy1$HwAk_YDdzBYgk+p8;e&g85|l`a|Nm"
    "`^RDfhH0*=`8<WsR(hWP+UFERBjn|<&C5h7nq+bX_Z$MNw~6hDq2aKna9h#r>eZ`H<AZZ==+a)"
    "3xt;bWZ(XSJp#d`p3a03?-{DCw$Ipvj6dXVMxa}g2pUcDttG=paxryHODjXok&jqY00RTv$pYk&R-^;>pP-h6gJ!KMpZ#zKw$#vpar-&`jx&IW*bTKtOF$N<wHEtiD"
    "RQN_#IYImoKl@-pdS=MR827PC)4Rf5&h1%sy-2cX!t1-VU(u{;`eIjZiwVCBmWl6t{@DOqlvp?O!FSZGhhIG`vKIuiU~xqPtg1kSMyN=u&0P~o+nDD<4G%cR<7fS^uC8v3ZIAFd1iVu|ciP3gFT(Uh9b~f~<}SI%g*8^S{Z#zSat>ssM^ceNs>%e1$TfO#u0iQA#K6=p"
    "1|NJg`aV@>^&khYC=jvq^hlOFF&;lxOOI=>(#1T`Q0koMuyTlM)"
    "2LaMQ@cSiqNAUU38o+d@$*vxe6UC-@u?}xFBLuIm~qc!1@W`<3R>LxM|"
    "eUC)K}tVJpshUsVEF-mJh@<p&t_Jr#iS5dVyX=ubc<Xu15ne)6}W-86`|#?8mr|&r`$X_~>n)e+Q{p-BP?Zj=yQHFTB|G"
    "nylO+`CdA}#^9Ud$5Q6Zgn_7rF_QN3p&u06@E$Izo5+}V6nfwT9}JD156=4{+M&=bQZW1^7WPmDrir%{%CN%EeZxt1^=0;tfi27jS=&w7NBCqc!AwYVOTLapot>}AGZyPdilA-`uLCT90#tq;@I0iJ*A6Ik1D<3dW_Rw&?X0P}a&$iNEzzfwGMVG?V`KWf|86);|DEjf"
    "$G|X+=<b8NK5*RRq-A_m$pQ5k6*P#A%nTDO1nnzQux-)4u0PAOYUupV{*8tM@}!}H7LuOzdi3Kd&?4pXH$ITn!&Kc417=Af{5SGZjUfj<XygdRlC&gf*><`Kg1JOzB3cUlISzHr8-lsZXDjdG_BgUKu&k|2amtu-u4V6VfG2_}Vgc{m)k3>3y+V4d^BuWlgjTkB`3N9@"
    ";4Y<K*$>moFs+RrqbY}rS8hj?k(bt$XiSqlnAhsJXl}1zQz!J9+j)"
    "gb-=shzq73^GypefSFb9S9nMH(mmnz?+mBR4*&OgAw6&qMmc_Wyg{8sNHhTl8B)OGL?n)h|"
    "09TU-yDTYy5S7LD%Ou^WuSYSiGYJ?X2n2r&>RI!T;1D&dDuBR%G-9d#-B{JFDl~xLB^Xq6**Kv>G"
    "faAgp<V;U{G1$e=KnTWzCyxesyO8wTXBfE3ja+#T9=oWW&hL6hUa*{x+%(HbadD*?Z!QH$1h9L|"
    "iJHY8v(~A2#%_nn%$v!?rDR|zIxjJOdbO(a!E46a8Adx6%s?qXB7ogv;dU%qXP0N}b_nfo6*>jy4fCchZwy{_d;B=<9w>Q)CT%b9lda`6_;$sGEd{&-c4omzC~3rF"
    "YMP?C#ka)c#qlFkpiQzpZ0I0+xWo<k6Bg-K=!-oLXK7a;4Et}e4(wrA4ttmnsl%o;;j!Q?swNlYmU!av*6|LW9Q;|"
    "pc?^~3B`PYG>3(qO9bIgQC*#*DJJj@U`(~mS?6q#gR(na4`Fi_#hw>-c&l#R<v&(x{0XA$0xWa$}k8LtKJ1O=)"
    "^TCGr2b3S*7?PzeO`97j-1I~@"
    ";73OQ8y{z=@&N3u0OJsVb}-bo0t)~6i(ks-f9~DuphKQo7_&b2c_UzH<`G2k08%Hwm^CLVZtgYbI`=sEH#!48GosHII<)"
    "+2XlEl$*>di2$`4ae2Kbx|4#4jz|JB>yr2GTVAmj;K1_9DB8Y>7>t#is2D%uD++q7%1)"
    "6HT}#omg_{j`$`-2f8-=xji@x7FbIb*t1YEz|Ow"
    "NNPC?us4w*Y-=S`Q{Et1>!pL&JTB8k@juXt)vyZ%@zO0Mwb}Ng63WefDM46=uTufh2D*$b%zbQrwqs`7pe2?OXqGYOo;VYF8q3+=^}f_Cm3gqN3;gCJ*_y1|$kJ-Ri%f^?E|LZ(l~1L^3k$EI=f7$HKCRzqeSz){=e;`?{gpSu5)^pomFw<MweW_c7w(m9?u9<*6#8aS"
    "_&(ZV8Em1jG*C}r3OUFR7EW#gA(hSd!aU~7d$FRh?xkm`bbFabQSJJh;&HhwUeZIxw!8${JoE;Yz%<l<A5N&fmA626|"
    "EP<*|2z6OkbWm~*w90_tUO=I)sy!ZmnG?DaAJ8DoVQN0>ZSF26@O)>IqHW=_4?r}yu87pU-|stb}_&A=#A0$@?vjazU|"
    "g4c`foQtNf=xTK{L4"
    "zx42>QGd`)A>LW2^~1@!#z4OXi4FQIU;1?HJI37~%-*@`2D(YSLgw_0sHd`(O1p#gWKDoR=B35_>9ew9k>s?BiVFQ$n+<Orge4uTY$wZLUjMBjzka~DdM4%V?s}KJ?U><6BYg_JC2CgpG|P3$uj)v@{dnjS+F`nFaTmKLw&?!?cl;9W=eIGZB}G+@uzf|mDhgXr`Y*u0"
    "#kBucwL2Hbc^A~yeFm5s?ghLE$a@L5Hz9mJGRj-ia89=F(r$n;&6NWlRa>EIcmLn!%ipy3MmP1{+*i20w#i%ASne+`^b~oD3f+b7Pk@z=;2(8Z8B*5-@|q_dr@Yw1AfB!*rD2Dw-qz}NIW7C$F2^Uq_k!QJ{76m=hlGFe&S#%F?zlShm8I=ggefU2{6*FZA*l?C6;3~H"
    "g<(otGw`<7kv*|`>xuvR8gVIcDF`rl&^NAWZZ_`ge_B-U6(nA!Ab~v08Q-ncvl!@OV1-!ipctPD-8(~4m{y&HPBGB=_Zi9`rcXVi;0&Nxn0`jVj!$Rkd}UzceQVTz<_Z6e|1|jg)_+p@C&3BmGt|K6H>ISgUsB!(yh}@uO=^B{Nj&aYJ5bV2dD|_+l<$#7>0(}I4?_9t"
    "-^5~l8H?4*i`Bq^y&hB$LdIev^yT)+(8HC-@w>AY>*7^1Ytxj*%25gqfnRt>qY0|"
    "bDgdF5Fz}Ur%LO^T3MvPN%-Vcq{Cv<&OT-D9tpbjJ8Q?4c&{;xpsTeGd=zMU|"
    "9bMoBU0+)w+TKA7nfehXJ3Eo8!RLcU4g>Nz?=12x(M3l|%IkO1&7rqfuiktbA6$Gx3_K<Bm5W5{"
    "R<tuRZS4Gu54)r#2r!ET2hA7q(IV+2ETnB@IKt<M@#Pna-aGd3dCGEFCJtv6-m+2wr2)"
    "Xh<r+zc0oGPPr5o@w0_66_#NO4b0~**rZb@=!#Z)LnX6B-?{5po4!CdQa<oUSq)Aze+<-5_GbFstB<06H-5@iA$)"
    "qc*SK7uYM<I87@mh1KN!6kILn)|s)z30N=GDzd)0Q=kM"
    ";JH&tO?PP?ku8o5VQ9g$NRW@u2Yp&3L4m9*MWK{co36Igo$+_%)"
    "6WMp&CSgk0uOWY8_*lJA3p!Mjn88t74T2B97OL!oMGbqjeK5UE<R6LW_U(?;Hb=fR&5WCQZx}tQ6v@MtCC!W+GdD~v|"
    "OF3h`kgYp+Fka_i8%CaGR;kepVSjA6$ZVULkJB&rJ+rvI3(5m9kL5fEG<s"
    "NYrK}MKi0NksN($YHeC4)R1Ge-S_P;YR=2Ma^Qnk(M@|_p}c45qWV&qr1slT>(O5V7V}J(@~KFf4*IQLpjY9_9r|"
    "Omcqg9^k`%;f=fG`R-YR#{lQKZ2a^AZ;JGf|Pbmxv~Zo2Dl?>cNhCv*E8{Qd-71l_@N{~)`|"
    "x7b**mG~dNU{cbIe<$;n>vOpHGLxBoo%oyXrkl`?"
    "^;yd6z&fWVR-oi|Zs&hFKE{(bzQd$v(RLbdjmkDMJi#=r^cFIA7@pd>$1!8k_&f6W#P3Ud_j3d)"
    "Ru5niLKeezfZYjbAi#S&cfP^#6W8N_<|NFV4eHVPb{==x%G#38&b^Q=P4&}z|3sg<Kw7MK<#~ps40@)|"
    "O+4yXzbn)1rmGL``V-B<V}`%u$0_XNxw95-@<uddc=@)k"
    "QNeT5?`pgogzL|*a67Dt<veqh>i|C}1(R<xJhknw@+DWWl=R)`2ly536a8Xg(XW|"
    "Iah^s2_mY>M^yb8?N_o1tH3L5bKDd6{^RgW*FwFDymm65b+{j<78);G#t=aoF*?w7kStHB%r+)#=<)"
    "$is!*aeDr0`Aj=XJ+rbEU_2>~Vbg7R;Ak#0#ce2cFo6FRrKajv5}@@dWp3"
    "DY{@_RVd*eZ{wb|0dD5~x~u4B@itkqt7HDkHYynkdawfbar#SkBIRN1BuKy23lI~TMiJ!X59yDgfxpw#*<^@9(U!vWP10}`dp6iaEBFwMJ{dk;7x~k*Rl0qiPj_LxTeJ5^I%-?Unp*25{bbXW9^Y#u7lvdUK;Nq|QKo)eENkODS;)}$!M1H%bv`(KKK#ycZYR{^YD3Jk"
    "#!WgSHo@XZOYy*F-U_@j!uxf389g;@7elC#ENT7t*032JnE}<3c-rl3q`kW#$YUEg+y<<5Zs4QS4OH3!*z5%8Tx&sH-80t`hv=tZrdvW;%9!1@?Z-NWvGH8xb8J;K5Pwac{QLv4j)`M^J%g7x|JjiHEFUXIU%O2SpRd4?&YF+O;}oRYc0QMemns<<KczNjZu=%xYI{Xf"
    "2xcY)f+@xIN#mTlF2rS)(bCZskv3_wI3{1BA8l$+Zriqv2XAHGSlKduQlSgn&cxUi9#3Y|#a}Quk+|"
    "K(hd;c3bLj%<aWrQitqZm2hdi87l+e@v@(&j;Ymq|nv^*K&+!ExC4}FulOF!x2?T(A_STE#!ocA|"
    "2>F4IFBW)ps&PmQg>*pM%0S=-wzPHX<leDNpX{U4NN6|-X"
    "a{MITlw;~O%;6A(FmELc+C<`lxetBK{|$s(eho(BmH)w<=qaM3RO>J$YHI6w1GA;@M-^W<;evjQtmQqd*LlL`UrXn!xq3rv&!!Y-eBW2g!w&IUe&giUM&HTIP`yBRVVo>|yFuCWSc)d0fdymR6MRm+juYtUOgOlAZ@s!>+cwXKmg<k``x~Fs4w`6EVKQ4jwDcrg^%d@P"
    "=p!M%bLUPa4y{l=zTRRF{$ow_u|D*Xu^+N1?EpmF)MteVRL)%+*aWHf83$w(cv}FNG&~V?11|"
    "0WnEIAnuIlLn{~^54-2BAY{>Imj@eFXzUPSefB>Gy&vhVO96|C)jj;hOg@1`e<ddud$U({>+_5Pw>W45uVmtqdU9aO|"
    "$9*n`VuRGs{x;Q)Gik(oXa_7Nrz}v?Fe_!JO"
    "6gC0!1_AUsL#-E(9|IT#fFcYo&wN#AugU78Sk`<X#+m;HjStiKLlPr@TrwxA?tMcvs(;(@9s2h}w{cj$SQR-w?_QsiF}PqOpuB}4Jiuwr1Jf5}WxVPh8u%<0<p5j90p74hY0M3%ZXe(;Kd$xYV){XIy!nZ775<N)PS>B^XAAt;8+sOrYdcLDwrX3!S?-3zS+P=IW&zHB"
    "c6rD+QWz#nxAhPev>1n}yq=DcPo_=0xl%jzC?@7U*dF_yR^ISz96x@d7kPi<Fy*z<U&(d?5puyWt)"
    "a5tkjpU#v+91ZnhN~CF1x@MezV{jbH^du_l=2`ygk&{Xz1q;Jyc$|"
    "yXkJC$FBQYKEmT2MJX~3RqdAZ!@kPKTIW;N?j5v8IzB`r6l|eEgo3o+m`G6A-m;16UGA!S"
    "=kLhA-#CI1*wMLN*I)M{=J>r@1P;Tn?u9MJ1n+ykNPmM;)WJ&S|"
    "E-0_QgX&D$F2{DTRiZCX~$$Spte`PEYD3EWZ3=jTqx;WjlQs3)hz0}KhOeiab5vLsOc#c(Akw*AoJAGxK+)"
    "%pSgAJhf>ckG}jBWx?``X?WH{4Yu3*%PMu^Bf1hF!m8k`rRAW@z7+G~a_}4KxPurn{"
    "%ihOS1{yJ`yp7Q*U@}yJ=;+{>+hVol7Ab&{%4I3})9;wnelUeOBI90tF-hMNS(>7K?+WtjpB%tO>{7CO_biN#Hrz*Jd5xb4w_VN&sdOexyZxsQb@S^=ulfg&Q~YKSD(8oPB-}ZhM@#<>=I^QwDblDqN)n`2bh%002Lqw5PjhJ`46u(9S7}1!$*H@4*c+{nwDrXg4<rXF"
    "`rSK^V$RnbhP&||rYEWPY+=o{{bnWSjtBeIUNt3uIj!=+{aFm;4Di?VO;Xd2_}+$SyV^+k2~3OrDUoh^^pD$2d}~Xp8_CzM?(57s)pLJv%fFp>U#^5FshZLe6FH?Xee1Of=WsGlCWYrh89F<-*GUCK6A5&+fEAHc!+l+<7C%lw{_UfIUsIcFc%ICP_{V+M3O1x?4Gzxa"
    "@Q_&xy(F#GDz$ydxJk)*_C2_09~5REf*Dh)w43aMa9UMin1z5FKI|YC>#v}k1(|"
    "L>mt=#ZIL7mzE!>~N{rXlT;^(W!_WeX$)PpaFdIH^4mW+nUo>34<YM4Ir81QW_!UcL2-VEu{AJZF{>O%Z{0->xpK~@2Xrg3|7eT280J`wDD)$HqqoLDz)0qh3iUNqe9O3A)duoa_#"
    "@hIS!u8J2NY#7;ie<SohU%(PYa4}i?@9EPb6X)h)`T}$-?XU<<^i++?-c+ES3ex8|"
    "r~vWv=OSn##-AYmkHTKFBx^u0z)`<V3npamXbE25fjIL6nd4^zXWA8TW<(HR%pnvl9R`G&LY};w9P*S6Q^*r}r7rqCJ?HhRb?ahGVnUu%F!PGB_!-3`=4?fUtfxT~B&R#5Oo*(z"
    "WMCI)zf8;Y(3P#6jiDgB<Q^%Mh@wADpHT$(-~z<c`sU6Er!OI5tRCgr<%1Zp>p8iWdmcSf97to<Z5sM(5iqH?T(FnCsS?p8wj<#E2VJsYEFNQlRa8{W;okW44VETu7osWUp8`F6fZN2W3HXUOR50r-5&UFh0V00hjOI$jUJ>>Uk#8u}N@a<_eySR-9GwwuGpc;vt?d%q"
    "F>Tc;bl9HL0c>GedYO1bbQpJor(9Mu_8p?=6m6lyv@(e|*t4i<&8e+anhj(cVksz=+C!hOQ#oskGln_E*3J_XNU@$n2+l>id*(z8zn+p2OrkJ0L{(X}n?-$yiiGF}=(l<SR~fBB<stnsols6iI2}WXzEUJvpOX|7YLa|!;Wwik({l_y91PQy(dm53CUls#P<j|@#CfT0"
    "zTEw4GCE9w%(-szF(HX0IT@mzk6zql<gYTSS;NLIUU>R9>S_7><N7Q_N2T`tSc*3p)"
    "8~4q79(G%^ze2rR>E#h(<EQU=%n&obckHpfOfx<;<WO%F@0Xbf(r9@Zh$DjED-8er?BK>?a{DRIHO^-84W9`b;>(>>c*Y$kDQek4WELUH4;jaCP2b0c5J)H#;&&@w_qv@Ip<+A"
    "JS@%sl+L|f>{zRWNhV*`ckHX`NED?_<{0e8tSbqA)ej9G<*D3`&Vvsb)m~n4@pttP7<yuv1+g?Htx6NEoW#*hu3Rv)"
    "LP_$tTBHrE&kIlPZRS7<qx$y_oa@KKEaYg5KNOJI=9@W{zjPvXL*mp83uk$hvH&k#$j!-9xM5#*dMpt{{4=U&_*|"
    "?tt3A+X&0P&G<$Qi$7KW}|"
    "h(Qc4nyrauD>+YQj1Sfj&pWr%5zMWMrqv-T<IMlUvEAaJ*eSA;S%fs}Hr9Y;=%Yd9ugqADqnZN-;4SF$0y<C4IHcH5g6*~uvLr!LrA!b#?c4`}ckxbWCy%V3KNB1Um=m46B?-F|@K+waAx*|uww|WW;N$WpGDKjo*B%$nlFSUvk>|1Kp9=FN73kj)vw^K*x8-Hi9MCh!"
    "!!)Bt`DKkVZl5`xBJXQ=j!ONq6gR>4#wI>D(o-TTIc=j8w&7x282ix6Wti4H-c9!%Yi@po=cs%7d@^x6zSr&=HT0n!OYa!*l~~i}bP%oK4UtQ9b+hTG!inGU$2$=ZC_(Mf>*DS_Mf*8%J`zpg4u{ZTOaCGC{Ek*K9xDh_X-iQfy(pL0+j`064tU7x)b)8rP0jB46R|3X"
    "@d(yu&WH91K}CC-f1)Qo5P#Z8@9Nna@qft1=O56&W-1*V|Ac64%b}qA9E_?l`jb1;^d%K?=KVTahUIAFy^Tr?iodJXH#wx}ProPI#6h*gb(kil`O|Jq-%9A>9Sac8DZ|xASH%3LnD$4y<O=<B`rDhEpJY|$;GR=)I2{;wL*rj7OQ5D?AD+m~<XsJ0V&Y?jH=O!@9a)r|"
    "pCaE~oXkt%0XqiJWgA5BYf2Z-=_Ox0<FNKW8f`*AY#)gu%1U8XSdwuE#u|"
    "8aVXWS)XuqV(=JLKe)aAa1M{3*P1bGi5#=)kdxXGLi{>89%#3nSjk8>C3bB@V3@h;ag$iNgw?drp%>$644Iw_h{d#swXGF3JLN8;<o5{$I4EouTF-mr4eVb8$Q7bat2@(u=ijcQ}5retJ8"
    "EO(Et&*#H4<S8O-fI0E6)E*X|FaP}iu%FWHjh-MEoUpQbhL*&cTSgd?r+10I9s1V(v@2Pk{p8iul%zJ=HFFjnpbOx4^p77|v9LNVoRb>p<^OR3q#EpC?>DW&5rV<#R&{+|Fs{#N#~}Q6&6+{XBwe6??D8o%Ukb6iyhGJ<aE1-M)Id>O!=YY7ti4hwnj7;DeZG=+g83kZ"
    "O;rJZVibx%I$76#s_m(5F{o}|6GHl6W8^Q>qu<f(-2>~^ssGEP<4xh*SYq+a1)Nx>u`wPc@3R#$h4c-F>3SAr)"
    "{%#JL;o<3m8YEbxr(oR-E%yUb4*jx`t}dan#UjJB-l3N`5@;<anRv~V2tYV=N+Z6xxK;B3%nVHKR87tJ?JRR#I{SJVXwAN)aS*-9}sWw(N2!ddB#vt"
    "v5Yl1#-Roawk$a=W+VG@J<>xgF&22(_;k*dnD9K8*04U;Q}lQ=Vb+}XtUZme6kt#1Y5xs5heXafS=*_G5vSCSpoO9oBB82;(uUyHmwQpvn|Xa*=7K(F-Dc6Rj<`nUk{k<JAdIpKWk2GLP-eA~VC&sVvu@x%>cOTigA`}~HL-4?Xa5hZQ!6h"
)
