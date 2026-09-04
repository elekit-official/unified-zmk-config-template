# unified-zmk-config-template

sosho キーボード用の ZMK firmware 設定です。

## キーマップ図の生成

キーボードの物理配置と、各レイヤーでどのキーが割り当てられているかを SVG 画像として生成できます。分割キーボードの形が分かるように、実際の物理レイアウト定義を優先して描画します。

```sh
python3 tools/render_keymap.py
```

生成ファイルは `keymap-drawings/` に出力されます。標準では、左側が trackpad、右側が trackball の実機構成で生成します。

- `default_layer.svg`
- `layer_1.svg`
- `layer_2.svg`
- `layer_3.svg`

キーだけの図、または左右同じポインティングデバイスの図を生成したい場合は `--variants` を指定します。

```sh
python3 tools/render_keymap.py --variants keys
python3 tools/render_keymap.py --variants trackpad
python3 tools/render_keymap.py --variants trackball
```

生成元は次のファイルです。

- `config/sosho.keymap`
- `boards/shields/sosho/sosho-layouts.dtsi`
- `boards/shields/sosho/sosho.layout.json`

trackpad / trackball / rotary encoder の表示は、shield overlay、dtsi、keymap の sensor-bindings を元にしています。標準図では左側に trackpad、右側に trackball を配置します。trackpad は 26-29 番キー下の空白部分中央、trackball は 30-33 番キー下の空白部分中央に大きめに描画し、上端を 36 番キーの行と揃えます。ロータリーエンコーダはキーと同じ 1U サイズで、29 番キー `B` の右隣列と 30 番キー `N` の左隣列に描画します。38 番キーは左エンコーダの下、39 番キーはその右、41 番キーは右エンコーダの下、40 番キーはその左に配置します。中央部が詰まらないよう、図面上では右手側を少し外へ広げて描画しています。ZMK の設定ファイルにはポインティングデバイス本体の正確な座標は含まれていないため、trackpad / trackball の配置は左右キー配列から推定した見やすい位置に描画しています。

GitHub Actions でも push、pull request、手動実行時に同じ画像を生成します。Actions の実行結果から `keymap-drawings` artifact を開くと、生成された SVG 画像を確認できます。
