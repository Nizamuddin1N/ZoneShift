.PHONY: setup demo download run app test clean
setup:
	python -m venv .tools
	.tools/bin/python -m pip install -r requirements-tools.txt
	python -m pip install -r requirements.txt
demo:
	python -m zoneshift.cli demo
download:
	python -m zoneshift.cli download --start $(START) --end $(END)
run:
	python -m zoneshift.cli run
app:
	streamlit run app/streamlit_app.py
test:
	python -m unittest discover -s tests -v
clean:
	python -m zoneshift.cli clean
