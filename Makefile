# Passo inicial em um clone novo:  make init   (ou make configure)
PYTHON ?= $(shell command -v python3 2>/dev/null || command -v python 2>/dev/null || echo python)

.PHONY: init configure doctor test help

help:
	@echo "make init       baixa o Waters/Supremica oficial e prepara o harness (alias: configure)"
	@echo "make doctor     confere Java e JARs"
	@echo "make test       roda os testes"
	@echo "Opcoes: make init ARGS='--force --tag RELEASE_2.8 --arch amd64'"

init configure:
	$(PYTHON) scripts/configure.py $(ARGS)
	$(PYTHON) supremica.py doctor

doctor:
	$(PYTHON) supremica.py doctor

test:
	$(PYTHON) -m unittest discover -s tests -v
