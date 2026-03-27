"""
네이버 마케팅 관리 프로그램 - 스크래핑 모듈
============================================
- 모듈1: 마케팅지도 (현황 대시보드)
- 모듈2: 글 작성 전 경쟁글 분석
- 모듈3: 실행 후 성과 추적

2026-03 기준 네이버 검색결과 HTML 구조 대응:
- where=view (VIEW 탭): 블로그+카페 통합 결과 (서버사이드 렌더링)
- where=kin (지식인): 질문/답변 결과 (서버사이드 렌더링)
- 포스트 컨테이너: div.GCg7umIxO_bBkf_g0nXj
- 제목 링크: a.P_gXr2Vm5cF3ms_AxCoa (VIEW), a.uI1b5x9xQ1MkHBfLgt3g (지식인)
- 날짜: span.sds-comps-profile-info-subtext
"""

import requests
from bs4 import BeautifulSoup
import time
import hashlib
import hmac
import base64
import re
from urllib.parse import urljoin
from typing import Optional

# ──────────────────────────────────────────────
# 공통 설정
# ──────────────────────────────────────────────

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Referer": "https://search.naver.com/",
}

NAVER_SEARCH_URL = "https://search.naver.com/search.naver"

# 포스트 컨테이너 선택자 (네이버 SDS 디자인 시스템)
POST_CONTAINER_SEL = "div.GCg7umIxO_bBkf_g0nXj"
# VIEW 탭 제목 링크 선택자
VIEW_TITLE_SEL = "a.P_gXr2Vm5cF3ms_AxCoa"
# 지식인 질문 제목 선택자
KIN_TITLE_SEL = "a.uI1b5x9xQ1MkHBfLgt3g"
# 날짜 선택자
DATE_SEL = "span.sds-comps-profile-info-subtext"


def _get_soup(url: str, params: dict = None) -> BeautifulSoup:
    """URL에서 HTML을 가져와 BeautifulSoup 객체 반환"""
    resp = requests.get(url, headers=HEADERS, params=params, timeout=15)
    resp.raise_for_status()
    return BeautifulSoup(resp.text, "lxml")


def _safe_int(text: str) -> int:
    """문자열에서 숫자만 추출하여 int 반환"""
    if not text:
        return 0
    nums = re.sub(r"[^\d]", "", text)
    return int(nums) if nums else 0


def _parse_view_posts(soup: BeautifulSoup, source_filter: str = None) -> list[dict]:
    """
    VIEW 탭 (where=view) 검색결과에서 포스트 파싱 (requests 폴백용)
    """
    posts = []
    containers = soup.select(POST_CONTAINER_SEL)

    for container in containers:
        title_el = container.select_one(VIEW_TITLE_SEL)
        if not title_el:
            continue

        href = title_el.get("href", "")
        title = title_el.get_text(strip=True)

        if "ader.naver.com" in href:
            continue

        if "blog.naver.com" in href:
            source = "blog"
        elif "cafe.naver.com" in href:
            source = "cafe"
        else:
            continue

        if source_filter and source != source_filter:
            continue

        date_el = container.select_one(DATE_SEL)
        date_text = date_el.get_text(strip=True) if date_el else ""

        posts.append({
            "제목": title,
            "URL": href,
            "작성일": date_text,
            "출처": source,
        })

    return posts


def _parse_search_page(driver, query: str, where: str = "blog", source_filter: str = None) -> list[dict]:
    """
    이미 열린 Selenium 드라이버로 네이버 검색 탭 파싱 (드라이버 재사용)
    """
    from urllib.parse import quote
    ssc_map = {"blog": "tab.blog.all", "article": "tab.cafe.all"}
    ssc = ssc_map.get(where, f"tab.{where}.all")
    url = f"{NAVER_SEARCH_URL}?ssc={ssc}&where={where}&sm=tab_jum&query={quote(query)}"
    driver.get(url)
    time.sleep(3)

    for _ in range(10):
        driver.execute_script("window.scrollTo(0, document.body.scrollHeight)")
        time.sleep(0.5)

    soup = BeautifulSoup(driver.page_source, "lxml")
    posts = []
    seen_urls = set()

    for a in soup.select("a[href]"):
        href = a.get("href", "")
        text = a.get_text(strip=True)

        if not text or len(text) < 8:
            continue
        if "ader.naver.com" in href:
            continue

        found_source = ""
        clean_url = ""
        if re.search(r"blog\.naver\.com/\w+/\d+", href):
            found_source = "blog"
            clean_url = href.split("?")[0]
        elif re.search(r"cafe\.naver\.com/\w+/\d+", href):
            found_source = "cafe"
            clean_url = href

        if not found_source or not clean_url:
            continue
        if source_filter and found_source != source_filter:
            continue
        if clean_url in seen_urls:
            continue

        found_date = ""
        container = a
        for _ in range(4):
            container = container.parent if container else None
            if not container:
                break
            date_el = container.select_one(DATE_SEL)
            if not date_el:
                for sp in container.select("span.sub"):
                    sp_text = sp.get_text(strip=True)
                    if re.search(r"\d{4}\.\d{2}\.\d{2}|전$", sp_text):
                        date_el = sp
                        break
            if date_el:
                found_date = date_el.get_text(strip=True)
                break

        seen_urls.add(clean_url)
        posts.append({
            "제목": text,
            "URL": clean_url,
            "작성일": found_date,
            "출처": found_source,
        })

    return posts


def _parse_search_selenium(query: str, where: str = "blog", source_filter: str = None) -> list[dict]:
    """단독 호출용 래퍼 (드라이버 자동 생성/종료)"""
    driver = _get_selenium_driver()
    try:
        return _parse_search_page(driver, query, where, source_filter)
    finally:
        driver.quit()


# ──────────────────────────────────────────────
# 네이버 광고 API (키워드 검색량)
# ──────────────────────────────────────────────

def get_search_volume(keywords: list[str], api_key: str, secret_key: str, customer_id: str) -> dict:
    """
    네이버 검색광고 API로 키워드 검색량 조회
    Returns: {키워드: {"월간검색량_PC": int, "월간검색량_모바일": int}}
    """
    timestamp = str(int(time.time() * 1000))
    path = "/keywordstool"
    method = "GET"

    sign_str = f"{timestamp}.{method}.{path}"
    signature = hmac.new(
        secret_key.encode("utf-8"),
        sign_str.encode("utf-8"),
        hashlib.sha256
    ).digest()
    signature_b64 = base64.b64encode(signature).decode("utf-8")

    url = f"https://api.searchad.naver.com{path}"
    headers = {
        "X-API-KEY": api_key,
        "X-CUSTOMER": customer_id,
        "X-Signature": signature_b64,
        "X-Timestamp": timestamp,
    }

    result = {}
    for i in range(0, len(keywords), 5):
        batch = keywords[i:i+5]
        params = {
            "hintKeywords": ",".join(batch),
            "showDetail": "1",
        }
        try:
            resp = requests.get(url, headers=headers, params=params, timeout=15)
            resp.raise_for_status()
            data = resp.json()

            for item in data.get("keywordList", []):
                kw = item.get("relKeyword", "")
                if kw in keywords:
                    pc = item.get("monthlyPcQcCnt", 0)
                    mo = item.get("monthlyMobileQcCnt", 0)
                    if isinstance(pc, str):
                        pc = 10 if "<" in pc else _safe_int(pc)
                    if isinstance(mo, str):
                        mo = 10 if "<" in mo else _safe_int(mo)
                    result[kw] = {
                        "월간검색량_PC": pc,
                        "월간검색량_모바일": mo,
                        "월간검색량_합계": pc + mo,
                    }

            if i + 5 < len(keywords):
                time.sleep(0.5)
        except Exception as e:
            for kw in batch:
                if kw not in result:
                    result[kw] = {
                        "월간검색량_PC": f"에러: {e}",
                        "월간검색량_모바일": f"에러: {e}",
                        "월간검색량_합계": f"에러: {e}",
                    }

    for kw in keywords:
        if kw not in result:
            result[kw] = {
                "월간검색량_PC": "데이터없음",
                "월간검색량_모바일": "데이터없음",
                "월간검색량_합계": "데이터없음",
            }

    return result


# ──────────────────────────────────────────────
# 모듈1: 마케팅지도 - 지식인탭
# ──────────────────────────────────────────────

def module1_kin(keyword: str, top_n: int = 3) -> list[dict]:
    """
    지식인탭 상위 N개 글의 조회수, 작성일 수집
    """
    params = {"where": "kin", "query": keyword}
    soup = _get_soup(NAVER_SEARCH_URL, params)
    results = []

    # 새 구조: 질문 제목 링크
    title_links = soup.select(KIN_TITLE_SEL)[:top_n]

    for idx, title_el in enumerate(title_links, 1):
        title = title_el.get_text(strip=True)
        url = title_el.get("href", "")

        # 부모 컨테이너에서 날짜 찾기
        container = title_el
        for _ in range(8):
            container = container.parent
            if container and POST_CONTAINER_SEL.replace("div.", "") in " ".join(container.get("class", [])):
                break

        date_text = ""
        if container:
            date_el = container.select_one(DATE_SEL)
            if date_el:
                date_text = date_el.get_text(strip=True)

        # 조회수/작성일: 개별 페이지에서 추출 (더 정확)
        view_count = 0
        detail_date = ""
        if url:
            try:
                detail_soup = _get_soup(url)
                # span.infoItem 에서 "조회수 NNN" 과 "작성일YYYY.MM.DD" 추출
                for info_el in detail_soup.select("span.infoItem"):
                    info_text = info_el.get_text(strip=True)
                    if "조회" in info_text:
                        view_count = _safe_int(info_text)
                    elif re.search(r"\d{4}\.\d{2}\.\d{2}", info_text):
                        m = re.search(r"(\d{4}\.\d{2}\.\d{2})", info_text)
                        if m:
                            detail_date = m.group(1)
                time.sleep(0.3)
            except:
                pass

        results.append({
            "순위": idx,
            "제목": title[:50],
            "조회수": view_count,
            "작성일": detail_date if detail_date else date_text,
            "URL": url,
        })

    return results


# ──────────────────────────────────────────────
# 모듈1: 마케팅지도 - 블로그탭
# ──────────────────────────────────────────────

def _get_blog_date(url: str) -> str:
    """블로그 개별 페이지에서 정확한 작성일 추출"""
    try:
        soup = _get_soup(url)
        iframe = soup.select_one("iframe#mainFrame")
        if iframe and iframe.get("src"):
            src = iframe["src"]
            if src.startswith("//"):
                src = "https:" + src
            elif src.startswith("/"):
                src = urljoin(url, src)
            soup = _get_soup(src)

        # se_publishDate (스마트에디터) > YYYY. M. D.
        pub_el = soup.select_one("span.se_publishDate")
        if pub_el:
            m = re.search(r"(\d{4})\.\s*(\d{1,2})\.\s*(\d{1,2})", pub_el.get_text())
            if m:
                return f"{m.group(1)}.{int(m.group(2)):02d}.{int(m.group(3)):02d}."

        # date 클래스 중 가장 최신
        for el in soup.select("span.date, p.blog_date"):
            m = re.search(r"(\d{4})\.\s*(\d{1,2})\.\s*(\d{1,2})", el.get_text())
            if m:
                return f"{m.group(1)}.{int(m.group(2)):02d}.{int(m.group(3)):02d}."
    except:
        pass
    return ""


def _relative_to_absolute_date(text: str) -> str:
    """'3일 전', '2달 전', '1주 전' 같은 상대 날짜를 절대 날짜로 변환"""
    from datetime import datetime as dt, timedelta
    today = dt.now()

    m = re.match(r"(\d+)(일|시간|분|주|달|개월|년)\s*전", text.strip())
    if not m:
        return text

    num = int(m.group(1))
    unit = m.group(2)

    if unit == "분" or unit == "시간":
        target = today
    elif unit == "일":
        target = today - timedelta(days=num)
    elif unit == "주":
        target = today - timedelta(weeks=num)
    elif unit in ("달", "개월"):
        # 대략적 계산
        target = today - timedelta(days=num * 30)
    elif unit == "년":
        target = today - timedelta(days=num * 365)
    else:
        return text

    return target.strftime("%Y.%m.%d.")


def module1_blog(keyword: str, top_n: int = 5, _driver=None) -> list[dict]:
    """블로그탭 상위 N개 (드라이버 재사용 가능)"""
    if _driver:
        posts = _parse_search_page(_driver, keyword, where="blog", source_filter="blog")[:top_n]
    else:
        posts = _parse_search_selenium(keyword, where="blog", source_filter="blog")[:top_n]

    results = []
    for idx, post in enumerate(posts, 1):
        date_text = post["작성일"]
        if "전" in date_text:
            date_text = _relative_to_absolute_date(date_text)
        results.append({"순위": idx, "제목": post["제목"][:50], "작성일": date_text, "URL": post["URL"]})
    return results


def module1_cafe(keyword: str, top_n: int = 3, _driver=None) -> list[dict]:
    """카페탭 상위 N개 (드라이버 재사용 가능)"""
    if _driver:
        posts = _parse_search_page(_driver, keyword, where="article", source_filter="cafe")[:top_n]
    else:
        posts = _parse_search_selenium(keyword, where="article", source_filter="cafe")[:top_n]

    results = []
    for idx, post in enumerate(posts, 1):
        date_text = post["작성일"]
        if "전" in date_text:
            date_text = _relative_to_absolute_date(date_text)
        results.append({"순위": idx, "제목": post["제목"][:50], "작성일": date_text, "URL": post["URL"]})
    return results


def module1_all(keyword: str, blog_n: int = 5, cafe_n: int = 3) -> dict:
    """
    모듈1 통합: 1개 드라이버로 블로그+카페 한번에 수집 (속도 최적화)
    Returns: {"blog": [...], "cafe": [...]}
    """
    driver = _get_selenium_driver()
    try:
        blog_data = module1_blog(keyword, top_n=blog_n, _driver=driver)
        cafe_data = module1_cafe(keyword, top_n=cafe_n, _driver=driver)
    finally:
        driver.quit()
    return {"blog": blog_data, "cafe": cafe_data}


# ──────────────────────────────────────────────
# 모듈2: 경쟁글 분석 - 공통 함수
# ──────────────────────────────────────────────

def _analyze_post(url: str, keyword: str) -> dict:
    """
    개별 포스트에서 글자수, 사진수, 키워드 반복수 추출
    """
    result = {"글자수": 0, "사진수": 0, "키워드반복수": 0, "URL": url}

    try:
        soup = _get_soup(url)

        # iframe 내부 URL 추출
        iframe = soup.select_one("iframe#mainFrame") or soup.select_one("iframe#cafe_main")
        if iframe and iframe.get("src"):
            iframe_src = iframe["src"]
            if iframe_src.startswith("about:") or not iframe_src.strip():
                return result  # 카페 로그인 차단 → 분석 불가
            if iframe_src.startswith("//"):
                iframe_src = "https:" + iframe_src
            elif iframe_src.startswith("/"):
                iframe_src = urljoin(url, iframe_src)
            soup = _get_soup(iframe_src)

        # 본문 영역 선택
        content_area = (
            soup.select_one("div.se-main-container")
            or soup.select_one("div.__se_component_area")
            or soup.select_one("div#postViewArea")
            or soup.select_one("div.ContentRenderer")
            or soup.select_one("div.article_viewer")
            or soup.select_one("div#body")
        )

        if content_area:
            text = content_area.get_text(separator=" ", strip=True)
            result["글자수"] = len(text)

            # 사진수: se-image 컴포넌트의 img만 카운트 (스티커/아이콘 제외)
            photo_imgs = content_area.select("div.se-image img, div.se-imageStrip img")
            if not photo_imgs:
                # 구형 에디터 폴백
                photo_imgs = [
                    img for img in content_area.select("img")
                    if "postfiles.pstatic.net" in (img.get("data-lazy-src") or img.get("src") or "")
                ]
            result["사진수"] = len(photo_imgs)

            # 키워드반복수: 띄어쓰기 무시하여 매칭
            text_no_space = re.sub(r"\s+", "", text.lower())
            keyword_no_space = re.sub(r"\s+", "", keyword.lower())
            result["키워드반복수"] = text_no_space.count(keyword_no_space)

    except Exception as e:
        result["에러"] = str(e)

    return result


# ──────────────────────────────────────────────
# 모듈2: 경쟁글 분석 - 블로그
# ──────────────────────────────────────────────

def module2_blog(keyword: str, top_n: int = 3) -> dict:
    """
    블로그 상위 N개 글의 글자수/사진수/키워드반복수 분석 + 평균
    """
    view_posts = _parse_search_selenium(keyword, where="blog", source_filter="blog")[:top_n]

    posts = []
    for idx, vp in enumerate(view_posts, 1):
        if vp["URL"]:
            analysis = _analyze_post(vp["URL"], keyword)
            analysis["순위"] = idx
            analysis["제목"] = vp["제목"][:50]
            posts.append(analysis)
            time.sleep(0.5)

    avg = {"순위": "평균", "제목": "-"}
    if posts:
        for key in ["글자수", "사진수", "키워드반복수"]:
            values = [p.get(key, 0) for p in posts if isinstance(p.get(key, 0), (int, float))]
            avg[key] = round(sum(values) / len(values)) if values else 0
    else:
        avg.update({"글자수": 0, "사진수": 0, "키워드반복수": 0})

    return {"개별": posts, "평균": avg}


# ──────────────────────────────────────────────
# 모듈2: 경쟁글 분석 - 카페 (Selenium)
# ──────────────────────────────────────────────

def _get_selenium_driver():
    """Selenium Chrome 드라이버 생성 (headless) - 로컬/클라우드 자동 감지"""
    import os
    import shutil
    from selenium import webdriver
    from selenium.webdriver.chrome.service import Service
    from selenium.webdriver.chrome.options import Options

    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-gpu")
    options.add_argument("--window-size=1920,1080")
    options.add_argument(
        "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )

    # Streamlit Cloud (Linux) 환경: chromium 사용
    chromium_path = shutil.which("chromium") or shutil.which("chromium-browser")
    chromedriver_path = shutil.which("chromedriver")

    if chromium_path and chromedriver_path:
        options.binary_location = chromium_path
        service = Service(chromedriver_path)
    else:
        # 로컬(Windows) 환경: webdriver-manager 사용
        from webdriver_manager.chrome import ChromeDriverManager
        service = Service(ChromeDriverManager().install())

    return webdriver.Chrome(service=service, options=options)


def _analyze_cafe_post_selenium(driver, url: str, keyword: str) -> dict:
    """Selenium으로 카페 개별 글의 글자수, 사진수, 키워드반복수 추출"""
    result = {"글자수": 0, "사진수": 0, "키워드반복수": 0, "URL": url}

    try:
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support.ui import WebDriverWait
        from selenium.webdriver.support import expected_conditions as EC

        driver.get(url)
        time.sleep(2)

        # 카페는 iframe 안에 본문이 있음
        try:
            iframe = WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.ID, "cafe_main"))
            )
            driver.switch_to.frame(iframe)
        except:
            pass

        # 본문 로드 대기
        time.sleep(2)

        # 본문 영역 찾기
        content_el = None
        for sel in ["div.se-main-container", "div.__se_component_area",
                     "div.ContentRenderer", "div.article_viewer",
                     "div#postViewArea", "div.article_container"]:
            try:
                content_el = driver.find_element(By.CSS_SELECTOR, sel)
                if content_el:
                    break
            except:
                continue

        if content_el:
            # 글자수
            text = content_el.text or ""
            result["글자수"] = len(text)

            # 사진수: se-image 컴포넌트 img 또는 postfiles 이미지
            try:
                photo_imgs = content_el.find_elements(By.CSS_SELECTOR, "div.se-image img, div.se-imageStrip img")
                if not photo_imgs:
                    all_imgs = content_el.find_elements(By.CSS_SELECTOR, "img")
                    photo_imgs = [
                        img for img in all_imgs
                        if "postfiles.pstatic.net" in (img.get_attribute("src") or "")
                    ]
                result["사진수"] = len(photo_imgs)
            except:
                pass

            # 키워드반복수 (띄어쓰기 무시)
            text_no_space = re.sub(r"\s+", "", text.lower())
            keyword_no_space = re.sub(r"\s+", "", keyword.lower())
            result["키워드반복수"] = text_no_space.count(keyword_no_space)

        # 메인 프레임으로 복귀
        driver.switch_to.default_content()

    except Exception as e:
        result["에러"] = str(e)
        try:
            driver.switch_to.default_content()
        except:
            pass

    return result


def module2_cafe(keyword: str, top_n: int = 3) -> dict:
    """
    카페 상위 N개 글의 글자수/사진수/키워드반복수 분석 + 평균
    Selenium으로 카페 본문에 접근
    """
    params = {"where": "view", "query": keyword}
    soup = _get_soup(NAVER_SEARCH_URL, params)

    view_posts = _parse_view_posts(soup, source_filter="cafe")[:top_n]

    posts = []
    driver = None
    try:
        driver = _get_selenium_driver()

        for idx, vp in enumerate(view_posts, 1):
            if vp["URL"]:
                analysis = _analyze_cafe_post_selenium(driver, vp["URL"], keyword)
                analysis["순위"] = idx
                analysis["제목"] = vp["제목"][:50]
                posts.append(analysis)
                time.sleep(0.5)
    except Exception as e:
        # Selenium 초기화 실패 시 빈 결과
        for idx, vp in enumerate(view_posts, 1):
            posts.append({
                "순위": idx, "제목": vp["제목"][:50],
                "글자수": 0, "사진수": 0, "키워드반복수": 0,
                "에러": f"Selenium 오류: {e}",
            })
    finally:
        if driver:
            driver.quit()

    avg = {"순위": "평균", "제목": "-"}
    if posts:
        for key in ["글자수", "사진수", "키워드반복수"]:
            values = [p.get(key, 0) for p in posts if isinstance(p.get(key, 0), (int, float))]
            avg[key] = round(sum(values) / len(values)) if values else 0
    else:
        avg.update({"글자수": 0, "사진수": 0, "키워드반복수": 0})

    return {"개별": posts, "평균": avg}


# ──────────────────────────────────────────────
# 모듈3: 성과 추적
# ──────────────────────────────────────────────

def _url_match(href: str, target: str) -> bool:
    """두 URL이 같은 글을 가리키는지 비교"""
    def extract_id(url: str) -> str:
        # ? 이전 부분만 사용
        url = url.split("?")[0].rstrip("/")
        parts = url.split("/")
        for part in reversed(parts):
            if part.isdigit():
                return part
        return url

    id1 = extract_id(href)
    id2 = extract_id(target)
    if id1 and id2 and id1 == id2:
        return True
    # 부분 문자열 매칭
    target_clean = target.split("?")[0].rstrip("/")
    href_clean = href.split("?")[0].rstrip("/")
    return target_clean in href_clean or href_clean in target_clean


def _check_exposure_integrated(keyword: str, target_url: str) -> dict:
    """
    통합검색(네이버 첫 페이지)에서 target_url 노출 여부 확인
    where=nexearch (통합검색)
    """
    try:
        driver = _get_selenium_driver()
        try:
            from urllib.parse import quote
            url = f"{NAVER_SEARCH_URL}?where=nexearch&query={quote(keyword)}"
            driver.get(url)
            time.sleep(4)

            from bs4 import BeautifulSoup
            soup = BeautifulSoup(driver.page_source, "lxml")

            for a in soup.select("a[href]"):
                href = a.get("href", "")
                if _url_match(href, target_url):
                    return {"탭": "통합검색", "순위": "노출", "상태": "노출"}
        finally:
            driver.quit()

    except Exception as e:
        return {"탭": "통합검색", "순위": "에러", "상태": f"에러: {e}"}

    return {"탭": "통합검색", "순위": "미노출", "상태": "미노출"}


def _find_ranking_selenium(keyword: str, target_url: str, tab_name: str,
                            where: str, source_filter: str = None) -> dict:
    """
    Selenium으로 특정 탭에서 target_url의 순위를 찾음
    """
    try:
        posts = _parse_search_selenium(keyword, where=where, source_filter=source_filter)

        for idx, post in enumerate(posts, 1):
            if _url_match(post["URL"], target_url):
                return {"탭": tab_name, "순위": idx, "상태": "발견"}

    except Exception as e:
        return {"탭": tab_name, "순위": "에러", "상태": f"에러: {e}"}

    return {"탭": tab_name, "순위": "-", "상태": "미발견"}


def module3_track(keyword: str, target_url: str) -> list[dict]:
    """
    모듈3: 내 글의 노출/순위 추적
    - 통합검색: 노출/미노출
    - 블로그탭: 순위
    - 카페탭: 순위
    """
    results = []

    # 1. 통합검색 (노출 여부만)
    results.append(_check_exposure_integrated(keyword, target_url))

    # 2. 블로그탭 (순위)
    results.append(_find_ranking_selenium(keyword, target_url,
                                          tab_name="블로그", where="blog", source_filter="blog"))

    # 3. 카페탭 (순위)
    results.append(_find_ranking_selenium(keyword, target_url,
                                          tab_name="카페", where="article", source_filter="cafe"))

    return results
