# Homebrew formula for mortal-ai.
#
# For a working tap, copy this file to a repo named `homebrew-tap`
# (i.e. github.com/pelayomendez/homebrew-tap) under `Formula/mortal-ai.rb`,
# then:  brew install pelayomendez/tap/mortal-ai
#
# Pure-stdlib package: installed by copying the module + a thin wrapper, so no
# build backend or network resources are needed at install time.
class MortalAi < Formula
  desc "A dead-simple mortality layer for AI agents (whisperd Clock Anchor peripheral)"
  homepage "https://github.com/pelayomendez/mortal-ai"
  url "https://github.com/pelayomendez/mortal-ai/archive/refs/tags/v0.1.0.tar.gz"
  sha256 "35c26e1cbac0605250467b72a43fdfbea1d4f00d1a03d9aea229baa63baa6832"
  license "MIT"

  depends_on "python@3.13"

  def install
    libexec.install "src/mortal"
    python = Formula["python@3.13"].opt_bin/"python3.13"
    (bin/"mortal").write <<~SH
      #!/bin/bash
      export PYTHONPATH="#{libexec}${PYTHONPATH:+:$PYTHONPATH}"
      exec "#{python}" -m mortal "$@"
    SH
    chmod 0755, bin/"mortal"
  end

  test do
    assert_match "mortal #{version}", shell_output("#{bin}/mortal --version")
    system bin/"mortal", "start", "1h"
    assert_match "alive", shell_output("#{bin}/mortal status")
  end
end
