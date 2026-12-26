# LiveContainer + SideStore

このリポジトリは非公式の統合版を GitHub Actions でビルドするためのものです。Apple Account の認証開始と完了で、実際のアプリ名と Bundle ID を送ります。利用者の Apple Account、確認コード、秘密鍵、証明書、ペアリングファイルは不要です。GitHub、チャット、Issue、実行ログに入力・添付しないでください。

## 対象と根拠

2026-12-27 JST に [SideStore #1861](https://github.com/SideStore/SideStore/issues/1861)、[iLoader #1648](https://github.com/nab138/iloader/issues/1648)、[SideInstaller の修正](https://github.com/FrizzleM/SideInstaller/commit/02dea1619ef7af29f21cc408481f1380960c6fc5) を確認しました。アプリ識別情報が欠けると認証開始時に -20970 となるという報告に基づく変更です。Apple による原因説明と実機での解決は未確認です。NSCocoaErrorDomain 3840 は別途切り分けます。

| ソース | 固定した版 | 確認内容 |
| --- | --- | --- |
| [LiveContainer](https://github.com/LiveContainer/LiveContainer/tree/8db91242de6e8aba139bbb97dcd897dc7ea6294b) | main 8db9124、3.8.16 | [公式 CI](https://github.com/LiveContainer/LiveContainer/actions/runs/50333973155) のアーカイブと統合処理を参照 |
| [統合用 SideStore](https://github.com/LiveContainer/SideStore/tree/6c257acf15ef95a47759aaf4ff73819d5305d03a) | LiveContainerSupport 6c257acf | 単体版 develop の代わりに統合用の gitlink を使用 |
| [SideSign](https://github.com/SideStore/SideSign/tree/752d1ef602aa792a432ffa1e71646dc1ecf7363c) | main 752d1ef | 公式の [2FA 修正 #5](https://github.com/SideStore/SideSign/pull/5) を含む。-20970 対応は未収録 |

[LCBootstrap.m](https://github.com/LiveContainer/LiveContainer/blob/8db91242de6e8aba139bbb97dcd897dc7ea6294b/LiveContainer/LCBootstrap.m#L571) が SideStoreApp.framework のゲストバンドルに mainBundle を切り替えます。公式 IPA での CFBundleName は SideStore、CFBundleIdentifier は com.SideStore.SideStore です。実行時の値は個人署名後にも確認してください。

- `patches/01-*` は送信直前の URLRequest を組み立てる箇所で init と complete にだけ X-Apple-Client-App-Name と X-Apple-I-Client-Bundle-Id を設定します。既存の cpd の capp、cbid、同名キーと競合する値は追加しません。既存のサービス名、User-Agent、認証対象、ヘッダー版、Anisette、apptokens、2FA、再試行条件を維持します。
- `patches/02-*` は Authentication.swift のアカウント、証明値、ヘッダー、レスポンス本文などのログ出力を除きます。呼び出し元や他ライブラリのログまで安全とは限りません。端末ログの全文を公開しないでください。
- `patches/03-*` は送信に使うリクエスト生成関数にテスト用バンドル情報とダミーの入力を渡します。実際の Apple 認証は行いません。

## 再ビルド

1. 対象は `koyuuuuu/LiveContainer-SideStore` です。Actions を有効にし、`fix/sidestore-auth` への push、または既定ブランチにワークフローがある状態で Actions → Verified IPA → Run workflow を実行します。タグなしの実行では Release は作りません。
2. [xcode-27 ランナー](https://github.com/actions/runner-images/blob/main/images/macos/xcode-27-arm64-Readme.md) 上で Xcode 27.2 を指定します。上流でもランナーを取得できずに終了する例があります。セットアップ開始前の割当失敗は再実行し、ビルドが始まった場合は最初のエラーと処理段階を確認します。検証用の Python テストは `python3 -m unittest discover -s tests -v` でも実行できます。
3. `versions.env` のコミット、サブモジュール、各コミット内の Package.resolved、dylibify 1.0 の SHA-256 を使用します。パッチ適用前検査と適用後の Git ツリー照合が失敗したら停止します。上流を更新するときは公式の修正有無を先に確認し、重複するパッチを外してから固定値と検査を見直してください。
4. Swift の ClientIdentityTests、ログ検査、Python テストが通ったら SideStore.ipa を生成して SHA-256 と中身を検査します。LiveContainer のアーカイブ後に同じ IPA のハッシュを再確認し、展開したバイナリとビルド結果を比較します。nightly 取得や代替版への切替はありません。
5. dylibify と ldid の変換後にウィジェット、設定、URL スキーム、ショートカットを統合します。ZIP の CRC、arm64 実行形式、埋め込み先の dylib 形式、両ヘッダー文字列、変換後バイナリの SHA-256、App Groups、拡張機能、メタデータを検査します。文字列の有無だけでは実際の通信成功は証明できません。
6. 成功後、Actions の `verified-ipa` を取得し、展開先で `shasum -a 256 -c SHA256SUMS` を実行します。統合版は `LiveContainer+SideStore.ipa` です。`SideStore.ipa` は入力確認用で、追加インストールしません。採用 SHA とツールの版は build.txt、検査結果は input.json と verification.json、依存解決結果は *.resolved にあります。

**公開範囲**　公開リポジトリの Actions Artifact はログインした第三者も取得可能です。保存は 7 日間です。個人署名済みのファイルを含めないでください。既存コミットに `v` で始まるタグを付けて push した時だけ、書込権限を持つ別ジョブで検証済みの成果物を Release の下書きに登録します。自動公開はしません。下書きや非公開の URL を端末から匿名取得できる前提にせず、権限のある利用者が取得して端末に渡します。

## 導入前の保全と中止条件

最初に端末全体と既存アプリのデータをバックアップし、読み戻せることを確認します。LiveContainer のゲストとデータコンテナ、共有領域、設定、既存 IPA とバージョンを保全します。既存の証明書・ペアリング情報は本人が管理する安全な場所に限定します。アプリの削除、サインアウト、証明書の失効は行いません。

1. 既存の自己更新に依存せず、App Store の [a-Shell mini](https://apps.apple.com/app/id1543537943) と第三者製 [siboot の修正版](https://github.com/FrizzleM/siboot/tree/f4f925c12aa23f08b3f43c866876318b15b75154/ashell) を候補とします。2.5.0 という版名だけでは修正を識別できません。固定コミットの ashell/bin/siboot.zip の SHA-256 は `8235cd5af825ebf86647dde80676bb4ba09f4b6094f5b16875d57801c90ca463` です。作者の [手順と制限](https://github.com/FrizzleM/siboot/blob/f4f925c12aa23f08b3f43c866876318b15b75154/ashell/README.md) を確認してください。自動更新される main や転載されたスクリプトを無確認で実行しないでください。
2. 作者の説明では、Apple Account 情報を端末上のツールに入力し、返されたセッションとペアリングを保持します。パスワードは保存せず、Anisette サーバーにアカウント情報を渡さないとされています。安全性の独立監査やこの端末での動作確認は未実施です。iOS 27 未満では既存ペアリングの取り込みが必要です。認証を連打しないでください。
3. ツールでローカルの統合版 IPA を選び、既存の開発チームと証明書を再利用できるか確認します。標準カタログの nightly を選ばないでください。個人署名後の application-identifier、App Groups、keychain-access-groups、拡張機能の識別子・権限、ゲストコンテナが既存版と一致するか、インストール前に照合します。比較や上書きが保証できない場合、削除・失効・追加枠を要求された場合はそこで中止します。
4. 上書き後は既存データを確認し、3 アプリの有効期限が実際に延びること、対象アプリの UPDATE が完了すること、既存ショートカットからの更新でも期限が延びることを個別に確認します。個人署名とこの確認は CI の範囲外です。
5. 失敗したら再試行を止めて段階とエラー番号を記録します。認証後の接続・インストール失敗は VPN、ペアリングの接続状態、必要な場合の DDI を確認します。3840 では取得 URL の応答コード、リダイレクト、Content-Type、JSON の妥当性、IPA の ZIP 整合性を順に確認します。他リポジトリや配布 JSON は変更しません。

切り戻しは保全した旧版を同一チーム・識別子・権限で再署名して上書きできる場合に限ります。旧版が新しいデータ形式を読めない場合や署名条件が合わない場合は中止してください。旧 IPA だけでの復元は保証されません。

## ライセンス

LiveContainer と統合用 SideStore の LICENSE は AGPL-3.0、SideSign は [README](https://github.com/SideStore/SideSign/tree/752d1ef602aa792a432ffa1e71646dc1ecf7363c#license) で GPL-3.0 を明示しています。統合手順は [上流のスクリプト](https://github.com/LiveContainer/LiveContainer/blob/8db91242de6e8aba139bbb97dcd897dc7ea6294b/.github/build_github.sh) を参照し、入力の制限と設定項目の統合を変更しました。変換ツール [dylibify](https://github.com/LiveContainer/dylibify) は MIT です。ライセンス本文は licenses/ を参照してください。再配布時は著作権表示、ライセンス、変更内容、該当する完全な対応ソースとビルド手順を提供し、同梱依存物の再配布条件も確認してください。
