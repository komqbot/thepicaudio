# Third-party software and content

The [MIT license](LICENSE) covers original ThePicAudio code, documentation and original example recipes. Retain its copyright and permission notice in copies or substantial portions. Upstream code, recordings, fonts, quotations, screenshots, videos, plugins and linked resources retain their own terms. No media library, interpreter, wheel, native library or FFmpeg executable is included in the skill ZIP. Installation fetches separate packages. An asset catalog entry cannot grant distribution rights. Review recording, synchronization, adaptation, publishing and standalone stem rights separately.

## Native components and distribution decisions

- [Pedalboard](https://github.com/spotify/pedalboard) is imported in-process. Its installed LICENSE contains GPL v3 and NOTICE identifies JUCE and VST3 SDK components. Preserve upstream notices. Review the GPL scope of the combined application before distributing it, frozen builds, containers, environments or plugins. Where the GPL applies to a combined distribution, provide the applicable GPL terms, notices and corresponding source including required build materials. Separate installation alone does not establish compatibility with proprietary distribution. No exception is assumed. [GPL text](https://www.gnu.org/licenses/gpl-3.0.html)
- [imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg) is a wrapper. The Windows executable selected during review reported --enable-gpl, --enable-version3 and --enable-libx264. Treat that build as GPL, verify the exact binary with -version and -L, and retain matching source, configuration, notices and build instructions if redistributed. Other builds differ. Reject nonfree builds for redistribution. Check codec patent requirements for intended markets. [FFmpeg licensing](https://ffmpeg.org/legal.html)
- [SoundFile](https://github.com/bastibe/python-soundfile) uses BSD terms for the Python wrapper. Its wheel may bundle [libsndfile](https://github.com/libsndfile/libsndfile) under LGPL 2.1 terms. Review bundled codecs and the precise license version. For LGPL components preserve notices and license text, provide corresponding library source and modifications when required, and permit replacement/relinking and debugging as required by the applicable terms. Check soxr similarly.
- Review wheel license files before shipping any binary stack. For example look for LLVM, BLAS/LAPACK, compiler runtimes, font and image codecs, bundled data and copyright notices. Preserve applicable attributions, source offers and modification terms. This inventory is a screening of the local Windows set. It is not clearance for binary redistribution or other platforms.

## Pinned package inventory

Versions follow [requirements.txt](requirements.txt). Direct includes environment checks and tests. Indirect includes the rest of the pinned installation. Labels summarize installed metadata and upstream package notices. Follow the links to inspect the release files. Verify again when changing pins or wheel builds.

|Package|Version|Use|License summary|
|---|---|---|---|
|[certifi](https://pypi.org/project/certifi/2026.11.20/)|2026.11.20|indirect|MPL-2.0|
|[cffi](https://pypi.org/project/cffi/2.1.1/)|2.1.1|indirect|MIT-0|
|[charset-normalizer](https://pypi.org/project/charset-normalizer/3.5.3/)|3.5.3|indirect|MIT|
|[cloudpickle](https://pypi.org/project/cloudpickle/3.1.3/)|3.1.3|indirect|BSD-3-Clause|
|[colorama](https://pypi.org/project/colorama/0.4.6/)|0.4.6|indirect|BSD|
|[contourpy](https://pypi.org/project/contourpy/1.4.0/)|1.4.0|indirect|BSD-3-Clause|
|[cycler](https://pypi.org/project/cycler/0.12.1/)|0.12.1|indirect|BSD-3-Clause|
|[decorator](https://pypi.org/project/decorator/5.3.2/)|5.3.2|indirect|BSD-2-Clause|
|[fonttools](https://pypi.org/project/fonttools/4.69.1/)|4.69.1|indirect|MIT|
|[idna](https://pypi.org/project/idna/3.22/)|3.22|indirect|BSD-3-Clause|
|[imageio-ffmpeg](https://pypi.org/project/imageio-ffmpeg/0.8.2/)|0.8.2|direct|BSD-2-Clause|
|[iniconfig](https://pypi.org/project/iniconfig/2.3.1/)|2.3.1|indirect|MIT|
|[joblib](https://pypi.org/project/joblib/1.6.0/)|1.6.0|indirect|BSD-3-Clause|
|[kiwisolver](https://pypi.org/project/kiwisolver/1.5.1/)|1.5.1|indirect|BSD-3-Clause|
|[lazy-loader](https://pypi.org/project/lazy-loader/0.6/)|0.6|indirect|BSD-3-Clause|
|[librosa](https://pypi.org/project/librosa/1.0.1/)|1.0.1|direct|ISC|
|[llvmlite](https://pypi.org/project/llvmlite/0.50.0/)|0.50.0|indirect|BSD-2-Clause AND Apache-2.0 WITH LLVM-exception|
|[matplotlib](https://pypi.org/project/matplotlib/3.11.2/)|3.11.2|direct|Matplotlib license + components|
|[msgpack](https://pypi.org/project/msgpack/1.2.4/)|1.2.4|indirect|Apache-2.0|
|[narwhals](https://pypi.org/project/narwhals/2.31.0/)|2.31.0|indirect|MIT|
|[numba](https://pypi.org/project/numba/0.68.1/)|0.68.1|indirect|BSD|
|[numpy](https://pypi.org/project/numpy/2.5.5/)|2.5.5|direct|BSD-3-Clause + bundled licenses|
|[packaging](https://pypi.org/project/packaging/26.4/)|26.4|indirect|Apache-2.0 OR BSD-2-Clause|
|[pedalboard](https://pypi.org/project/pedalboard/0.9.26/)|0.9.26|direct|GPL-3.0 (see LICENSE and NOTICE)|
|[pillow](https://pypi.org/project/pillow/13.0.0/)|13.0.0|direct|MIT-CMU|
|[platformdirs](https://pypi.org/project/platformdirs/4.16.0/)|4.16.0|indirect|MIT|
|[pluggy](https://pypi.org/project/pluggy/1.7.0/)|1.7.0|indirect|MIT|
|[pooch](https://pypi.org/project/pooch/1.9.0/)|1.9.0|indirect|BSD-3-Clause|
|[pycparser](https://pypi.org/project/pycparser/3.12/)|3.12|indirect|BSD-3-Clause|
|[Pygments](https://pypi.org/project/Pygments/2.21.1/)|2.21.1|indirect|BSD-2-Clause|
|[pyparsing](https://pypi.org/project/pyparsing/3.3.4/)|3.3.4|indirect|MIT|
|[pytest](https://pypi.org/project/pytest/9.2.0/)|9.2.0|direct|MIT|
|[python-dateutil](https://pypi.org/project/python-dateutil/4.0.0/)|4.0.0|indirect|BSD-3-Clause|
|[requests](https://pypi.org/project/requests/2.34.2/)|2.34.2|indirect|Apache-2.0|
|[scikit-learn](https://pypi.org/project/scikit-learn/1.10.0/)|1.10.0|indirect|BSD-3-Clause|
|[scipy](https://pypi.org/project/scipy/1.18.1/)|1.18.1|direct|BSD-3-Clause + bundled licenses|
|[soundfile](https://pypi.org/project/soundfile/0.14.0/)|0.14.0|direct|BSD-3-Clause|
|[soxr](https://pypi.org/project/soxr/1.2.0/)|1.2.0|indirect|LGPL-2.1-or-later|
|[threadpoolctl](https://pypi.org/project/threadpoolctl/3.8.0/)|3.8.0|indirect|BSD-3-Clause|
|[typing_extensions](https://pypi.org/project/typing_extensions/4.16.0/)|4.16.0|indirect|PSF-2.0|
|[tzdata](https://pypi.org/project/tzdata/2026.6/)|2026.6|indirect|Apache-2.0|
|[urllib3](https://pypi.org/project/urllib3/2.8.1/)|2.8.1|indirect|MIT|
