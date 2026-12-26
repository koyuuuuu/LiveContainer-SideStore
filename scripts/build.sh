#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
[[ ${GITHUB_ACTIONS:-} == true && ${RUNNER_OS:-} == macOS ]] || {
  echo 'Use GitHub Actions on macOS.' >&2
  exit 1
}
source versions.env
mkdir -p out
root=$PWD
lc=$root/upstream/LiveContainer
ss=$root/upstream/SideStore
sign=$ss/Dependencies/SideSign
checkout() {
  local repo=$1 path=$2 rev=$3
  git init -q "$path"
  git -C "$path" remote add origin "https://github.com/$repo.git"
  git -C "$path" fetch --depth=1 origin "$rev"
  git -C "$path" checkout --detach "$rev"
  test "$(git -C "$path" rev-parse HEAD)" = "$rev"
  git -C "$path" submodule update --init --recursive --jobs 4
}
checkout LiveContainer/LiveContainer "$lc" "$LC_SHA"
checkout LiveContainer/SideStore "$ss" "$SS_SHA"
test "$(git -C "$lc/litehook" rev-parse HEAD)" = "$LITEHOOK_SHA"
test "$(git -C "$ss/Dependencies/minimuxer" rev-parse HEAD)" = "$MINIMUXER_SHA"
bash scripts/patch.sh "$sign"
python3 scripts/check_logging.py "$sign/Sources/DeveloperPortal/Authentication.swift"
python3 -m unittest discover -s tests -v
xcodebuild -version
brew list ldid >/dev/null 2>&1 || brew install ldid
curl -fLsS --retry 3 https://github.com/LiveContainer/dylibify/releases/download/1.0/dylibify -o upstream/dylibify
echo "$DYLIBIFY_SHA256  upstream/dylibify" | shasum -a 256 -c -
chmod +x upstream/dylibify

echo '::group::SideSign request tests'
(cd "$sign" && swift test --force-resolved-versions -j 3 --filter ClientIdentityTests) 2>&1 | tee sidesign.log
grep -q 'ClientIdentityTests.*passed' sidesign.log
if grep -q 'fixture-private-value' sidesign.log; then
  echo 'Mock secret was logged' >&2
  exit 1
fi
echo '::endgroup::'
echo '::group::SideStore archive'
(
  cd "$ss"
  base=$(python3 scripts/ci/workflow.py get-marketing-version)
  version=$(python3 scripts/ci/workflow.py compute-normalized "$base" "$GITHUB_RUN_NUMBER" "${SS_SHA:0:8}")
  python3 scripts/ci/workflow.py set-marketing-version "$version"
  # Upstream CI omits the optional modern icon set.
  if [[ -d AltStore/Resources/Icons.xcassets/Modern ]]; then
    mv AltStore/Resources/Icons.xcassets/Modern "$root/upstream/Modern"
  fi
  # Match the fork's Makefile, with strict SwiftPM resolution.
  xcodebuild archive -archivePath "$ss/SideStore.xcarchive" -project AltStore.xcodeproj \
    -scheme SideStore -sdk iphoneos -configuration Release -onlyUsePackageVersionsFromResolvedFile \
    CODE_SIGNING_REQUIRED=NO AD_HOC_CODE_SIGNING_ALLOWED=YES CODE_SIGNING_ALLOWED=NO \
    DEVELOPMENT_TEAM=XYZ0123456 ORG_IDENTIFIER=com.SideStore
  make fakesign
  make ipa
  mv SideStore.ipa "$root/out/"
  git diff --exit-code -- AltStore.xcodeproj/project.xcworkspace/xcshareddata/swiftpm/Package.resolved
) 2>&1 | tee sidestore.log
echo '::endgroup::'
(cd out && shasum -a 256 SideStore.ipa > SideStore.ipa.sha256)
python3 scripts/verify.py out/SideStore.ipa > out/input.json

echo '::group::LiveContainer archive'
(
  cd "$lc"
  xcodebuild archive -archivePath "$lc/archive.xcarchive" -scheme LiveContainer \
    -onlyUsePackageVersionsFromResolvedFile -project LiveContainer.xcodeproj -sdk iphoneos -arch arm64 -configuration Release
) 2>&1 | tee livecontainer.log
echo '::endgroup::'

git -C "$lc" diff --exit-code -- LiveContainer.xcodeproj/project.xcworkspace/xcshareddata/swiftpm/Package.resolved
git -C "$sign" diff --exit-code
test "$(git -C "$sign" write-tree)" = "$PATCHED_TREE"
mkdir Payload
app=Payload/LiveContainer.app
side=$app/Frameworks/SideStoreApp.framework
mv "$lc/archive.xcarchive/Products/Applications/LiveContainer.app" "$app"
(cd out && shasum -a 256 -c SideStore.ipa.sha256)
unzip -q out/SideStore.ipa -d upstream/input
mv upstream/input/Payload/SideStore.app "$side"
cmp "$side/SideStore" "$ss/SideStore.xcarchive/Products/Applications/SideStore.app/SideStore"
upstream/dylibify "$side/SideStore" "$side/SideStore.dylib"
mv "$side/SideStore.dylib" "$side/SideStore"
ldid -S "$side/SideStore"
cp "$lc/.github/sidelc/LCAppInfo.plist" "$side/"
python3 scripts/integrate.py
ldid -S"$lc/.github/sidelc/LiveWidgetExtension_adhoc.xml" "$app/PlugIns/LiveWidgetExtension.appex/LiveWidgetExtension"
zip -qr out/LiveContainer+SideStore.ipa Payload -x '*/._*' '*/.DS_Store' '*/__MACOSX/*'
{
  cat versions.env
  shasum -a 256 patches/*.patch
  echo "AUTH_FIX=grand-slam-client-identity"
  echo "PROJECT_SHA=$GITHUB_SHA"
  echo "SIGN_TREE=$(git -C "$sign" write-tree)"
  xcodebuild -version
} > out/build.txt
cp "$ss/AltStore.xcodeproj/project.xcworkspace/xcshareddata/swiftpm/Package.resolved" out/SideStore.resolved
cp "$lc/LiveContainer.xcodeproj/project.xcworkspace/xcshareddata/swiftpm/Package.resolved" out/LiveContainer.resolved
cp "$sign/Package.resolved" out/SideSign.resolved
python3 scripts/verify.py out/SideStore.ipa out/LiveContainer+SideStore.ipa --converted "$side/SideStore" | tee out/verification.json
(cd out && shasum -a 256 *.ipa *.txt *.json *.resolved > SHA256SUMS && shasum -a 256 -c SHA256SUMS)
