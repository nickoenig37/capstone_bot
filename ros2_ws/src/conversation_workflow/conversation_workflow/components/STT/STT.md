## Install workflow for STT.py
- STT.py needs CUDA, which is already available, but needs some other things to allow CUDA to compile the library that whisper uses, which is CTranslate2. These are the steps towards doing that, and then installing the faster-whisper library to use the whisper model.

1. Make sure all pre-dependencies are intalled:

```
sudo apt-get update
sudo apt-get install -y build-essential cmake git libcudnn8 libcudnn8-dev
```

2. Compile CTranslate2 with the following steps:

```
# 1. Clone the repository
git clone --recursive https://github.com/OpenNMT/CTranslate2.git
cd CTranslate2

# 2. Create build directory
mkdir build
cd build

# 3. Configure the build (THIS IS THE MAGIC STEP)
# We explicitly tell it to turn on CUDA and cuDNN
cmake .. -DWITH_CUDA=ON -DWITH_CUDNN=ON -DWITH_MKL=OFF -DOPENMP_RUNTIME=COMP

# 4. Compile (This takes ~15 mins)
make -j4

# 5. Install the C++ library
sudo make install
sudo ldconfig

# 6. Install the Python wrapper for the library you just built
cd ../python
pip install .
```

3. Make sure STT.py works as expected, and then delete the cloned repo!