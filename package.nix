{ lib, stdenvNoCC, python3, speechd, makeWrapper }:

let
  python = python3.withPackages (ps: [ ps.pygame-ce ps.numpy ]);
in
stdenvNoCC.mkDerivation {
  pname = "see-by-ear";
  version = "3.13.0";
  src = lib.fileset.toSource {
    root = ./.;
    fileset = lib.fileset.unions [ ./see_by_ear.py ./see-by-ear.desktop ./README.md ./LICENSE ];
  };
  nativeBuildInputs = [ makeWrapper ];
  installPhase = ''
    runHook preInstall
    install -Dm644 see_by_ear.py $out/share/see-by-ear/see_by_ear.py
    install -Dm644 README.md $out/share/see-by-ear/README.md
    install -Dm644 LICENSE $out/share/see-by-ear/LICENSE
    install -Dm644 see-by-ear.desktop $out/share/applications/see-by-ear.desktop
    makeWrapper ${python}/bin/python3 $out/bin/see-by-ear \
      --add-flags $out/share/see-by-ear/see_by_ear.py \
      --prefix PYTHONPATH : ${speechd}/${python3.sitePackages}
    runHook postInstall
  '';
  meta = {
    description = "A driving game you play with your ears";
    mainProgram = "see-by-ear";
    platforms = lib.platforms.linux;
  };
}
