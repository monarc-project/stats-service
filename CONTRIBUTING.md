You are welcome to contribute to the MONARC Stats Service project.
There are many ways to contribute and participate.

Before starting to contribute please install the Git hook scripts:

```bash
$ git clone https://github.com/monarc-project/stats-service
$ cd stats-service/
$ poetry env use python3.14
$ poetry install
$ poetry run pre-commit install
```

After changing Python dependencies, regenerate `poetry.lock` with `poetry lock`
and export `requirements.txt` with Poetry's `poetry-plugin-export` plugin:
`poetry export --only main -f requirements.txt -o requirements.txt`. Keep the
exported hashes; the application image installs these exact runtime packages.

Tests require a disposable PostgreSQL database. Run `poetry run pytest`; the
default test database is `statsservice` on localhost with user `statsservice`
and password `password`. Set `STATSSERVICE_TEST_DATABASE_URI` to use a different
test database. The suite creates and drops its tables, so never select a database
containing data you need to keep.

Run `npm ci` and `npm test` for the dashboard JavaScript regressions. These
execute the installed Chart.js browser distribution without Node.js module
globals and check empty-database chart initialization and evolution request URLs.

Optional Docker checks use `STATSSERVICE_IMAGE_TESTS=1 poetry run pytest
tests/test_images.py`. Build the standalone image as
`monarc-stats-python314:local` and FrontOffice's `Dockerfile.stats` as
`monarc-stats-ubuntu2604:local` first, or select other images with
`STATSSERVICE_TEST_IMAGE` and `STATSSERVICE_TEST_FO_IMAGE`. These tests use
disposable containers and databases, not the running development stack.

Feel free to fork the code, play with it, make some patches and send us the pull
requests.

There is one main branch: what we consider as stable with frequent updates as
hot-fixes.

Features are developed in separated branches and then regularly merged into the
master stable branch.

If your contribution require some documentation changes, a pull-request in order
to update the documentation is strongly recommended. A compiled version of the
documentation is available [here](https://www.monarc.lu/documentation/stats-service/).

Please, do not open directly a GitHub issue if you think you have found a
security vulnerability. See our
[vulnerability disclosure](https://www.monarc.lu/community/vulnerability-disclosure/)
page.


## Building the documentation

Please provide documentation when changing, removing, or adding features.
Documentation resides in the project's [docs](docs/) folder.

```bash
$ pip install --upgrade -r requirements-doc.txt
$ make doc
```

It will generate several documentations per tags and development branches.

The documentation is available online
[here](https://www.monarc.lu/documentation/stats-service/).
