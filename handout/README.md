# 대기실에 들고 갈 한 장

`card.html` 은 틀이다. 그대로 인쇄하지 않는다. **자기 복기에서 나온 것으로 바꿔 쓴다**: 자기가 정한 자, 자기 입에서 나온 문장, 자기 버릇, 인성 답의 첫 문장.

남이 정리한 한 장은 면접장에서 떠오르지 않는다. 떠오르는 것은 자기가 문답하다 스스로 한 말이다.

## 만드는 법

```bash
cd handout
```

```bash
uv run --with pymupdf python make.py
```

`card.pdf` 와 쪽마다 그림(`card-1.png`)이 생긴다. 그림은 PDF 옆에 생긴다.

자기 것은 틀을 `notes/` 로 베껴 와서 고친다. `notes/` 는 git 이 올리지 않는다.

```bash
cp card.html card.css ../notes/
```

```bash
uv run --with pymupdf python make.py --html ../notes/card.html --out ../notes/card.pdf
```
 한글 글꼴은 macOS 의 AppleGothic 을 찾는다. 다른 운영체제나 다른 글꼴은 이렇게 알려 준다.

```bash
uv run --with pymupdf python make.py --font /글꼴/경로/NanumGothic.ttf
```

## 지킬 것

- A4 한 장, 두 단. 넘치면 줄인다. 줄일 때는 이미 몸에 붙은 것부터 뺀다.
- 그림 파일을 열어 잘린 줄이 없는지 눈으로 본다.
- 대기실에서 자료를 볼 수 있는지는 올해 수험생 유의사항으로 확인한다.
- 전날 밤에 새 내용을 넣지 않는다.
