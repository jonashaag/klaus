import contextlib
import tarfile
from io import BytesIO

import pytest
import requests
from dulwich import porcelain

from .utils import *


def test_repo_list():
    with serve():
        response = requests.get(UNAUTH_TEST_SERVER).text
        assert TEST_REPO_BASE_URL in response
        assert TEST_REPO_DONT_RENDER_BASE_URL in response
        assert TEST_REPO_NO_NEWLINE_BASE_URL in response
        assert TEST_INVALID_REPO_NAME in response


def test_repo_list_search_repo():
    with serve():
        response = requests.get(
            UNAUTH_TEST_SERVER + "?q=" + TEST_INVALID_REPO_NAME
        ).text
        assert TEST_REPO_BASE_URL not in response
        assert TEST_REPO_DONT_RENDER_BASE_URL not in response
        assert TEST_REPO_NO_NEWLINE_BASE_URL not in response
        assert TEST_INVALID_REPO_NAME in response


def test_repo_list_search_namespace():
    with serve():
        response = requests.get(UNAUTH_TEST_SERVER + "?q=" + NAMESPACE).text
        assert TEST_REPO_BASE_URL in response
        assert TEST_REPO_DONT_RENDER_BASE_URL not in response
        assert TEST_REPO_NO_NEWLINE_BASE_URL not in response
        assert TEST_INVALID_REPO_NAME not in response


def test_download():
    with serve():
        response = requests.get(UNAUTH_TEST_REPO_URL + "tarball/master/", stream=True)
        response_body = BytesIO(response.raw.read())
        tarball = tarfile.TarFile.gzopen("test.tar.gz", fileobj=response_body)
        with contextlib.closing(tarball):
            assert tarball.extractfile("test_repo@master/test.c").read() == b"int a;\n"


def test_no_newline_at_end_of_file():
    with serve():
        response = requests.get(UNAUTH_TEST_REPO_NO_NEWLINE_URL + "commit/HEAD/").text
        assert response.count("No newline at end of file") == 1


def test_commit_view_file_links():
    with serve():
        response = requests.get(UNAUTH_TEST_REPO_DONT_RENDER_URL + "commit/HEAD/").text
        for path in ["binary", "image.jpg", "toolarge"]:
            assert f'href="/dont-render/blob/HEAD/{path}"' in response


def test_tree_view():
    with serve():
        response = requests.get(UNAUTH_TEST_REPO_DONT_RENDER_URL + "tree/HEAD/")
        assert response.status_code == 200
        assert "caf\u00e9.txt" in response.text
        for path in ["binary", "image.jpg", "toolarge"]:
            assert f'href="/dont-render/blob/HEAD/{path}"' in response.text


def test_dont_render_binary():
    with serve():
        response = requests.get(
            UNAUTH_TEST_REPO_DONT_RENDER_URL + "blob/HEAD/binary"
        ).text
        assert "Binary data not shown" in response


def test_render_image():
    with serve():
        response = requests.get(
            UNAUTH_TEST_REPO_DONT_RENDER_URL + "blob/HEAD/image.jpg"
        ).text
        assert '<img src="/dont-render/raw/HEAD/image.jpg"' in response


def test_raw_view_headers():
    with serve():
        response = requests.get(UNAUTH_TEST_REPO_URL + "raw/HEAD/test.c")
        assert response.text == "int a;\n"
        assert response.headers["Content-Type"] == ""
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["Content-Security-Policy"] == "sandbox"


def test_dont_render_large_file():
    with serve():
        response = requests.get(
            UNAUTH_TEST_REPO_DONT_RENDER_URL + "blob/HEAD/toolarge"
        ).text
        assert "Large file not shown" in response


def test_regression_gh233_treeview_paths():
    with serve():
        response = requests.get(UNAUTH_TEST_REPO_URL + "tree/HEAD/folder").text
        assert "blob/HEAD/test.txt" not in response
        assert "blob/HEAD/folder/test.txt" in response


def test_path_inside_submodule():
    with serve():
        for view in ["blob", "raw", "tree", "blame", "submodule"]:
            response = requests.get(UNAUTH_TEST_REPO_URL + view + "/HEAD/submodule/f")
            assert response.status_code == 404, view


def test_display_invalid_repos():
    with serve():
        response = requests.get(UNAUTH_TEST_SERVER).text
        assert '<ul class="repolist invalid">' in response
        assert "<div class=name>invalid_repo</div>" in response


def test_submodule_view_not_a_submodule():
    with serve():
        response = requests.get(UNAUTH_TEST_REPO_URL + "submodule/HEAD/test.c")
        assert response.status_code == 404


@pytest.mark.parametrize(
    "module, filename, content",
    [
        (
            "markdown",
            "README.md",
            '[TOC]\n\n[docs](doc/a.md)\n\n# Usage\n\n`<a href="#x">`\n',
        ),
        (
            "docutils",
            "README.rst",
            ".. contents::\n\n`docs <doc/a.md>`_\n\nIntro\n=====\n\nUsage\n=====\n\n"
            '``<a href="#x">``\n',
        ),
    ],
)
def test_index_readme_anchor_links(tmp_path, module, filename, content):
    pytest.importorskip(module)
    repo = porcelain.init(str(tmp_path / "anchors"))
    (tmp_path / "anchors" / filename).write_text(content)
    porcelain.add(repo, [str(tmp_path / "anchors" / filename)])
    author = b"Test <test@example.org>"
    porcelain.commit(repo, message=b"readme", author=author, committer=author)
    client = klaus.make_app([repo.path], TEST_SITE_NAME).test_client()

    for url in ["/anchors/", "/anchors/HEAD"]:
        response = client.get(url).text
        assert f'href="{url}#usage"' in response
        assert 'href="#usage"' not in response
        assert 'href="doc/a.md"' in response

    # Other views have no <base>
    response = client.get(f"/anchors/blob/HEAD/{filename}").text
    assert 'href="#usage"' in response
