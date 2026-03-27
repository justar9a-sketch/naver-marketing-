"""
네이버 마케팅 관리 프로그램
===========================
모듈1: 마케팅지도 (현황 대시보드)
모듈2: 글 작성 전 경쟁글 분석
모듈3: 실행 후 성과 추적

실행: streamlit run app.py
"""

import io
import streamlit as st
import pandas as pd
from datetime import datetime
from scraper import (
    get_search_volume,
    module1_kin,
    module1_blog,
    module1_cafe,
    module1_all,
    module2_blog,
    module2_cafe,
    module3_track,
)

# ──────────────────────────────────────────────
# 페이지 설정
# ──────────────────────────────────────────────

st.set_page_config(
    page_title="네이버 마케팅 관리",
    page_icon="📊",
    layout="wide",
)

st.markdown("""
<style>
    .block-container { padding-top: 1rem; }
    .stTabs [data-baseweb="tab-list"] { gap: 8px; }
    .stTabs [data-baseweb="tab"] {
        padding: 10px 24px;
        font-size: 16px;
        font-weight: 600;
    }
    div[data-testid="stMetric"] {
        background: #f8f9fa;
        border-radius: 8px;
        padding: 12px 16px;
    }
    .avg-row { background-color: #e8f5e9 !important; font-weight: bold; }
</style>
""", unsafe_allow_html=True)

st.title("📊 네이버 마케팅 관리 프로그램")


# ──────────────────────────────────────────────
# 헬퍼: 엑셀 다운로드 버튼
# ──────────────────────────────────────────────

def excel_download_button(df: pd.DataFrame, filename: str, button_label: str, key: str):
    """DataFrame을 엑셀 파일로 다운로드하는 버튼"""
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="결과")
    buf.seek(0)
    st.download_button(
        label=button_label,
        data=buf,
        file_name=filename,
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        key=key,
    )


# ──────────────────────────────────────────────
# 사이드바: API 설정
# ──────────────────────────────────────────────

with st.sidebar:
    st.header("⚙️ API 설정")
    st.caption("네이버 검색광고 API (키워드 검색량 조회용)")

    api_key = st.text_input("API Key", type="password", key="api_key")
    secret_key = st.text_input("Secret Key", type="password", key="secret_key")
    customer_id = st.text_input("Customer ID", key="customer_id")

    st.divider()
    st.markdown("""
    **사용법**
    1. 키워드 직접 입력 또는 엑셀 파일 업로드
    2. 조회 버튼 클릭
    3. 결과 확인 후 엑셀로 다운로드

    **엑셀 파일 형식**
    - 모듈1,2: A열에 키워드 (1행은 헤더)
    - 모듈3: A열 키워드, B열 URL (1행은 헤더)

    **주의사항**
    - 과도한 조회 시 IP 차단 가능
    - 조회 간격을 두고 사용 권장
    """)

# ──────────────────────────────────────────────
# 탭 구성
# ──────────────────────────────────────────────

tab1, tab2, tab3 = st.tabs([
    "📍 모듈1: 마케팅지도",
    "🔍 모듈2: 경쟁글 분석",
    "📈 모듈3: 성과 추적",
])

# ──────────────────────────────────────────────
# 모듈1: 마케팅지도
# ──────────────────────────────────────────────

with tab1:
    st.subheader("📍 마케팅지도 — 현황 대시보드")
    st.caption("키워드를 입력하면 네이버 각 탭의 상위글 현황을 한눈에 보여줍니다.")

    m1_source = st.radio(
        "키워드 입력 방식", ["직접 입력", "엑셀 파일 업로드"],
        horizontal=True, key="m1_source",
    )

    keywords = []

    if m1_source == "직접 입력":
        keywords_input = st.text_input(
            "키워드 입력 (쉼표로 구분)",
            placeholder="예: 키성장영양제, 키크는법, 성장기영양제",
            key="m1_keywords",
        )
        if keywords_input.strip():
            keywords = [kw.strip() for kw in keywords_input.split(",") if kw.strip()]
    else:
        uploaded = st.file_uploader("엑셀 파일 업로드 (A열: 키워드)", type=["xlsx", "xls"], key="m1_file")
        if uploaded:
            try:
                df_upload = pd.read_excel(uploaded)
                keywords = [str(v).strip() for v in df_upload.iloc[:, 0].dropna() if str(v).strip()]
                st.success(f"{len(keywords)}개 키워드 불러옴: {', '.join(keywords[:10])}{'...' if len(keywords) > 10 else ''}")
            except Exception as e:
                st.error(f"파일 읽기 실패: {e}")

    if st.button("🔍 마케팅지도 조회", key="m1_btn", type="primary"):
        if not keywords:
            st.warning("키워드를 입력해주세요.")
        else:
            all_rows = []  # 엑셀 양식용: 키워드당 1행

            for kw_idx, keyword in enumerate(keywords):
                st.markdown(f"---")
                st.markdown(f"### 🔑 키워드: `{keyword}`")

                # 이 키워드의 엑셀 행 데이터
                row = {"키워드": keyword, "검색량": "", "최신화 날짜": datetime.now().strftime("%y-%m-%d"), "": ""}
                for n in range(1, 4):
                    row[f"지식인{n}"] = ""
                row[" "] = ""
                for n in range(1, 6):
                    row[f"블로그{n}"] = ""
                row["  "] = ""
                for n in range(1, 4):
                    row[f"카페{n}"] = ""

                # ── 검색량 ──
                vol_info = {}
                if api_key and secret_key and customer_id:
                    with st.spinner("검색량 조회 중..."):
                        vol_data = get_search_volume([keyword], api_key, secret_key, customer_id)
                        if keyword in vol_data:
                            v = vol_data[keyword]
                            vol_info = v
                            col1, col2, col3 = st.columns(3)
                            col1.metric("PC 검색량", f"{v['월간검색량_PC']:,}" if isinstance(v['월간검색량_PC'], int) else v['월간검색량_PC'])
                            col2.metric("모바일 검색량", f"{v['월간검색량_모바일']:,}" if isinstance(v['월간검색량_모바일'], int) else v['월간검색량_모바일'])
                            col3.metric("합계", f"{v['월간검색량_합계']:,}" if isinstance(v['월간검색량_합계'], int) else v['월간검색량_합계'])
                            row["검색량"] = v.get("월간검색량_합계", "")
                else:
                    st.info("💡 사이드바에서 네이버 검색광고 API 키를 입력하면 검색량도 확인할 수 있어요.")

                col_kin, col_blog, col_cafe = st.columns(3)
                kin_data, blog_data, cafe_data = [], [], []

                # 지식인 수집 (requests - 빠름)
                with col_kin:
                    st.markdown("#### 📗 지식인 (상위 3개)")
                    with st.spinner("지식인 수집 중..."):
                        try:
                            kin_data = module1_kin(keyword, top_n=3)
                            if kin_data:
                                st.dataframe(
                                    pd.DataFrame(kin_data)[["순위", "제목", "조회수", "작성일"]],
                                    use_container_width=True, hide_index=True,
                                )
                            else:
                                st.caption("결과 없음")
                        except Exception as e:
                            st.error(f"에러: {e}")

                # 블로그+카페 통합 수집 (Selenium 1회)
                with st.spinner("블로그+카페 수집 중... (1회 통합 조회)"):
                    try:
                        combined = module1_all(keyword, blog_n=5, cafe_n=3)
                        blog_data = combined["blog"]
                        cafe_data = combined["cafe"]
                    except Exception as e:
                        blog_data, cafe_data = [], []
                        st.error(f"블로그/카페 수집 에러: {e}")

                with col_blog:
                    st.markdown("#### 📘 블로그 (상위 5개)")
                    if blog_data:
                        st.dataframe(
                            pd.DataFrame(blog_data)[["순위", "제목", "작성일"]],
                            use_container_width=True, hide_index=True,
                        )
                    else:
                        st.caption("결과 없음")

                with col_cafe:
                    st.markdown("#### 📙 카페 (상위 3개)")
                    if cafe_data:
                        st.dataframe(
                            pd.DataFrame(cafe_data)[["순위", "제목", "작성일"]],
                            use_container_width=True, hide_index=True,
                        )
                    else:
                        st.caption("결과 없음")

                # ── 엑셀 행에 결과 채우기 ──
                for i, item in enumerate(kin_data[:3], 1):
                    row[f"지식인{i}"] = f"조회수{item.get('조회수', 0)}, {item.get('작성일', '')}"
                for i, item in enumerate(blog_data[:5], 1):
                    row[f"블로그{i}"] = item.get("작성일", "")
                for i, item in enumerate(cafe_data[:3], 1):
                    row[f"카페{i}"] = item.get("작성일", "")

                all_rows.append(row)

            if all_rows:
                st.session_state["m1_results"] = all_rows

    if "m1_results" in st.session_state and st.session_state["m1_results"]:
        st.markdown("---")
        # 엑셀 양식 컬럼 순서 고정
        columns = ["키워드", "검색량", "최신화 날짜", "",
                    "지식인1", "지식인2", "지식인3", " ",
                    "블로그1", "블로그2", "블로그3", "블로그4", "블로그5", "  ",
                    "카페1", "카페2", "카페3"]
        df_all = pd.DataFrame(st.session_state["m1_results"])[columns]
        st.dataframe(df_all, use_container_width=True, hide_index=True)
        timestamp = datetime.now().strftime("%m%d_%H%M")
        excel_download_button(df_all, f"마케팅지도_{timestamp}.xlsx", "📥 결과 엑셀 다운로드", "m1_dl")

# ──────────────────────────────────────────────
# 모듈2: 경쟁글 분석
# ──────────────────────────────────────────────

with tab2:
    st.subheader("🔍 경쟁글 분석 — 글 작성 전 사전조사")
    st.caption("상위노출 글의 스펙(글자수, 사진수, 키워드반복수)을 분석하여 작성 기준을 잡습니다.")

    m2_source = st.radio(
        "키워드 입력 방식", ["직접 입력", "엑셀 파일 업로드"],
        horizontal=True, key="m2_source",
    )

    m2_keywords = []

    if m2_source == "직접 입력":
        keyword_m2 = st.text_input(
            "분석할 키워드 (쉼표로 구분하여 여러 개 가능)",
            placeholder="예: 키성장영양제, 키크는법",
            key="m2_keyword",
        )
        if keyword_m2.strip():
            m2_keywords = [kw.strip() for kw in keyword_m2.split(",") if kw.strip()]
    else:
        uploaded = st.file_uploader("엑셀 파일 업로드 (A열: 키워드)", type=["xlsx", "xls"], key="m2_file")
        if uploaded:
            try:
                df_upload = pd.read_excel(uploaded)
                m2_keywords = [str(v).strip() for v in df_upload.iloc[:, 0].dropna() if str(v).strip()]
                st.success(f"{len(m2_keywords)}개 키워드 불러옴")
            except Exception as e:
                st.error(f"파일 읽기 실패: {e}")

    if st.button("🔍 경쟁글 분석 시작", key="m2_btn", type="primary"):
        if not m2_keywords:
            st.warning("키워드를 입력해주세요.")
        else:
            all_m2_results = []

            for keyword_m2_item in m2_keywords:
                st.markdown(f"---")
                st.markdown(f"### 🔑 키워드: `{keyword_m2_item}`")

                col_blog2, col_cafe2 = st.columns(2)

                with col_blog2:
                    st.markdown("#### 📘 블로그 상위 3개 분석")
                    with st.spinner("블로그 포스트 분석 중... (개별 글 접속)"):
                        try:
                            blog_result = module2_blog(keyword_m2_item, top_n=3)
                            if blog_result["개별"]:
                                df_individual = pd.DataFrame(blog_result["개별"])
                                display_cols = ["순위", "제목", "글자수", "사진수", "키워드반복수"]
                                available_cols = [c for c in display_cols if c in df_individual.columns]
                                st.dataframe(df_individual[available_cols], use_container_width=True, hide_index=True)

                                avg = blog_result["평균"]
                                st.markdown("**📊 평균값**")
                                c1, c2, c3 = st.columns(3)
                                c1.metric("평균 글자수", f"{avg.get('글자수', 0):,}")
                                c2.metric("평균 사진수", f"{avg.get('사진수', 0)}")
                                c3.metric("평균 키워드반복", f"{avg.get('키워드반복수', 0)}")

                                for item in blog_result["개별"]:
                                    all_m2_results.append({"키워드": keyword_m2_item, "탭": "블로그", "순위": item.get("순위"), "제목": item.get("제목"), "글자수": item.get("글자수", 0), "사진수": item.get("사진수", 0), "키워드반복수": item.get("키워드반복수", 0)})
                                all_m2_results.append({"키워드": keyword_m2_item, "탭": "블로그", "순위": "평균", "제목": "-", "글자수": avg.get("글자수", 0), "사진수": avg.get("사진수", 0), "키워드반복수": avg.get("키워드반복수", 0)})
                            else:
                                st.caption("결과 없음")
                        except Exception as e:
                            st.error(f"에러: {e}")

                with col_cafe2:
                    st.markdown("#### 📙 카페 상위 3개 분석")
                    with st.spinner("카페 글 분석 중... (개별 글 접속)"):
                        try:
                            cafe_result = module2_cafe(keyword_m2_item, top_n=3)
                            if cafe_result["개별"]:
                                df_individual = pd.DataFrame(cafe_result["개별"])
                                display_cols = ["순위", "제목", "글자수", "사진수", "키워드반복수"]
                                available_cols = [c for c in display_cols if c in df_individual.columns]
                                st.dataframe(df_individual[available_cols], use_container_width=True, hide_index=True)

                                avg = cafe_result["평균"]
                                st.markdown("**📊 평균값**")
                                c1, c2, c3 = st.columns(3)
                                c1.metric("평균 글자수", f"{avg.get('글자수', 0):,}")
                                c2.metric("평균 사진수", f"{avg.get('사진수', 0)}")
                                c3.metric("평균 키워드반복", f"{avg.get('키워드반복수', 0)}")

                                for item in cafe_result["개별"]:
                                    all_m2_results.append({"키워드": keyword_m2_item, "탭": "카페", "순위": item.get("순위"), "제목": item.get("제목"), "글자수": item.get("글자수", 0), "사진수": item.get("사진수", 0), "키워드반복수": item.get("키워드반복수", 0)})
                                all_m2_results.append({"키워드": keyword_m2_item, "탭": "카페", "순위": "평균", "제목": "-", "글자수": avg.get("글자수", 0), "사진수": avg.get("사진수", 0), "키워드반복수": avg.get("키워드반복수", 0)})
                            else:
                                st.caption("결과 없음")
                        except Exception as e:
                            st.error(f"에러: {e}")

            if all_m2_results:
                st.session_state["m2_results"] = all_m2_results

    if "m2_results" in st.session_state and st.session_state["m2_results"]:
        st.markdown("---")
        df_m2 = pd.DataFrame(st.session_state["m2_results"])
        timestamp = datetime.now().strftime("%m%d_%H%M")
        excel_download_button(df_m2, f"경쟁글분석_{timestamp}.xlsx", "📥 결과 엑셀 다운로드", "m2_dl")

# ──────────────────────────────────────────────
# 모듈3: 성과 추적
# ──────────────────────────────────────────────

with tab3:
    st.subheader("📈 성과 추적 — 내 글 모니터링")
    st.caption("내 글의 URL과 키워드를 입력하면 각 탭에서의 순위와 조회수를 확인합니다.")

    m3_source = st.radio(
        "입력 방식", ["직접 입력", "엑셀 파일 업로드"],
        horizontal=True, key="m3_source",
    )

    m3_items = []

    if m3_source == "직접 입력":
        st.caption("한 줄에 하나씩: `키워드, URL` 형식으로 입력 (쉼표로 구분)")
        m3_text = st.text_area(
            "키워드, URL 입력",
            placeholder="키성장영양제, https://blog.naver.com/myid/123456789\n키크는법, https://blog.naver.com/myid/987654321",
            height=150,
            key="m3_text",
        )
        if m3_text.strip():
            for line in m3_text.strip().split("\n"):
                line = line.strip()
                if not line:
                    continue
                parts = line.split(",", 1)
                if len(parts) == 2:
                    kw = parts[0].strip()
                    url = parts[1].strip()
                    if kw and url:
                        m3_items.append({"키워드": kw, "URL": url})
            if m3_items:
                st.info(f"{len(m3_items)}개 항목 입력됨")
    else:
        st.caption("엑셀 형식: A열=키워드, B열=URL (1행은 헤더)")
        uploaded = st.file_uploader("엑셀 파일 업로드", type=["xlsx", "xls"], key="m3_file")
        if uploaded:
            try:
                df_upload = pd.read_excel(uploaded)
                for _, row in df_upload.iterrows():
                    kw = str(row.iloc[0]).strip() if pd.notna(row.iloc[0]) else ""
                    url = str(row.iloc[1]).strip() if len(row) > 1 and pd.notna(row.iloc[1]) else ""
                    if kw and url:
                        m3_items.append({"키워드": kw, "URL": url})
                st.success(f"{len(m3_items)}개 항목 불러옴")
                for item in m3_items[:5]:
                    st.caption(f"  - {item['키워드']} → {item['URL']}")
                if len(m3_items) > 5:
                    st.caption(f"  ... 외 {len(m3_items) - 5}개")
            except Exception as e:
                st.error(f"파일 읽기 실패: {e}")

    max_page = st.slider("검색 범위 (페이지 수)", 1, 5, 3, key="m3_pages",
                          help="상위 몇 페이지까지 검색할지 설정 (1페이지=10개)")

    if st.button("📈 순위 추적 시작", key="m3_btn", type="primary"):
        if not m3_items:
            st.warning("키워드와 URL을 입력해주세요.")
        else:
            all_m3_results = []

            for item_idx, m3_item in enumerate(m3_items):
                kw = m3_item["키워드"]
                url = m3_item["URL"]

                st.markdown(f"---")
                st.markdown(f"### 🔑 `{kw}` → {url}")

                with st.spinner(f"[{item_idx+1}/{len(m3_items)}] 통합검색/블로그탭/카페탭에서 검색 중..."):
                    try:
                        results = module3_track(kw, url)
                        if results:
                            cols = st.columns(3)
                            icons = {"통합검색": "🔍", "블로그": "📘", "카페": "📙"}

                            for i, r in enumerate(results):
                                with cols[i]:
                                    tab_name = r["탭"]
                                    icon = icons.get(tab_name, "📄")
                                    st.markdown(f"#### {icon} {tab_name}")

                                    if tab_name == "통합검색":
                                        if r["상태"] == "노출":
                                            st.metric("상태", "노출")
                                            st.success("노출 확인")
                                        else:
                                            st.metric("상태", "미노출")
                                            st.warning("미노출")
                                    else:
                                        if r["상태"] == "발견":
                                            st.metric("순위", f"{r['순위']}위")
                                            st.success("발견")
                                        else:
                                            st.metric("순위", "-")
                                            st.caption("미발견")

                                all_m3_results.append({"키워드": kw, "URL": url, "탭": r["탭"], "순위": r["순위"], "상태": r["상태"], "조회일시": datetime.now().strftime("%Y-%m-%d %H:%M")})

                            st.markdown("#### 📋 종합 결과")
                            st.dataframe(pd.DataFrame(results)[["탭", "순위", "상태"]], use_container_width=True, hide_index=True)
                        else:
                            st.warning("결과를 가져오지 못했습니다.")
                    except Exception as e:
                        st.error(f"에러: {e}")

            if all_m3_results:
                st.session_state["m3_results"] = all_m3_results

    if "m3_results" in st.session_state and st.session_state["m3_results"]:
        st.markdown("---")
        df_m3 = pd.DataFrame(st.session_state["m3_results"])
        timestamp = datetime.now().strftime("%m%d_%H%M")
        excel_download_button(df_m3, f"성과추적_{timestamp}.xlsx", "📥 결과 엑셀 다운로드", "m3_dl")

# ──────────────────────────────────────────────
# 푸터
# ──────────────────────────────────────────────

st.markdown("---")
st.caption("⚠️ 네이버 스크래핑은 HTML 구조 변경 시 선택자(selector) 수정이 필요할 수 있습니다.")
