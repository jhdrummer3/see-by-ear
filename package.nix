{ lib, stdenvNoCC, python3, speechd, piper-tts, fetchurl, makeWrapper }:

let
  python = python3.withPackages (ps: [ ps.pygame-ce ps.numpy ps.onnxruntime ps.pathvalidate ]);
  # The natural voices (Piper): the narrator is LJ Speech (public domain), and the
  # rivals use LibriTTS-R (CC BY 4.0), which has 904 different speakers.
  hf = "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US";
  voices = [
    (fetchurl { url = "${hf}/ljspeech/medium/en_US-ljspeech-medium.onnx";
                sha256 = "6f52a751e2349abe7a76735eb09dc1875298c77ea2342ffd2fef79ff81b87f22"; })
    (fetchurl { url = "${hf}/ljspeech/medium/en_US-ljspeech-medium.onnx.json";
                sha256 = "141d612cc0a95ed7efc1ca936b845c2364967f2e9217c5dbfcf69fc4d6c65860"; })
    (fetchurl { url = "${hf}/libritts_r/medium/en_US-libritts_r-medium.onnx";
                sha256 = "10bb85e071d616fcf4071f369f1799d0491492ab3c5d552ec19fb548fac13195"; })
    (fetchurl { url = "${hf}/libritts_r/medium/en_US-libritts_r-medium.onnx.json";
                sha256 = "b471dc60d2d8335e819c393d196d6fbf792817f40051257b269878505bc9afb3"; })
  ];
in
stdenvNoCC.mkDerivation {
  pname = "see-by-ear";
  version = "3.15.0";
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
    mkdir -p $out/share/see-by-ear/voices
    ${lib.concatMapStrings (v: ''
      cp ${v} $out/share/see-by-ear/voices/${v.name}
    '') voices}
    makeWrapper ${python}/bin/python3 $out/bin/see-by-ear \
      --add-flags $out/share/see-by-ear/see_by_ear.py \
      --set SEE_BY_EAR_VOICES $out/share/see-by-ear/voices \
      --prefix PYTHONPATH : ${speechd}/${python3.sitePackages}:${piper-tts}/${python3.sitePackages}
    runHook postInstall
  '';
  meta = {
    description = "A driving game you play with your ears";
    mainProgram = "see-by-ear";
    platforms = lib.platforms.linux;
  };
}
