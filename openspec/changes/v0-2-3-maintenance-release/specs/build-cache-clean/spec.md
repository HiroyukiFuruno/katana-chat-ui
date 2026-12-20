## ADDED Requirements

### Requirement: producer target initialization
通常producerは新規または空のrepository内targetをGit境界検査後に初期化 MUST。既存の非空無タグtarget、不正タグ、source、外部、symlinkを自動的に所有扱いしてはならない MUST。

#### Scenario: producer creates reports before Cargo
- **WHEN** 新規targetへ画像取得reportを作成してからCargoを実行する
- **THEN** report作成前に標準所有タグが存在し、実build後のguarded cleanupと再cleanupが成功する

### Requirement: standalone producer lease lifetime
standalone initializerは共通build-cache lockのshared lease内で初期化し、子producerが終了するまでleaseを保持 MUST。子commandの引数と終了コードを保持 MUST。

#### Scenario: cleanup overlaps the image producer
- **WHEN** 画像取得producerが初期化またはreport書込みを実行中にcleanupが開始される
- **THEN** cleanupはnonblocking exclusive leaseを取得できずexit 3で拒否され、producer終了後に取得可能になる

#### Scenario: child fails
- **WHEN** 子producerがexit 7で終了する
- **THEN** wrapperもexit 7を返し、leaseを解放する
