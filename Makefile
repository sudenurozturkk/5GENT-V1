# 5GENT — kurulum ve test komutları. Ayrıntı: docs/KURULUM.md
PYTHON ?= python3
VENV   ?= .venv
OPEN5GS_INSA ?= /tmp/open5gs_fuzz_build

.PHONY: yardim kur kur-sistem test test-agir agir-hazirla lint bicim tip denetim docker temizle

yardim:
	@echo "make kur          Python sanal ortamı + geliştirme araçları (.venv)"
	@echo "make kur-sistem   Ubuntu 24.04 sistem paketleri (sudo; clang/ASan, bubblewrap, meson...)"
	@echo "make test         Hızlı testler (derleme ağacı gerektirenler kendini atlar)"
	@echo "make agir-hazirla Open5GS'i ASan+libFuzzer ile derler ($(OPEN5GS_INSA))"
	@echo "make test-agir    agir-hazirla + tüm testler"
	@echo "make denetim      lint + tip + test"
	@echo "make docker       Docker imajı (Dockerfile)"

kur:
	$(PYTHON) -m venv $(VENV)
	$(VENV)/bin/pip install -q --upgrade pip
	$(VENV)/bin/pip install -q -e ".[gelistirme]"

kur-sistem:
	sudo ./scripts/sistem_paketleri.sh

test:
	$(PYTHON) scripts/testleri_kos.py

agir-hazirla:
	bash fivegent/hat/hedefler/open5gs_fuzz/derle_fuzz.sh $(OPEN5GS_INSA)

test-agir: agir-hazirla test

lint:
	$(PYTHON) -m ruff check .

bicim:
	$(PYTHON) -m ruff format --check scripts

tip:
	$(PYTHON) -m mypy scripts fivegent/guvenlik/yalitim.py fivegent/guvenlik/model_uc.py fivegent/hat/model_saglayici.py

denetim: lint tip test

docker:
	docker build -t fivegent:0.1.0 .

temizle:
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
