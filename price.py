import re
from datetime import date, timedelta

import pandas as pd
import streamlit as st
import yfinance as yf
from dateutil.relativedelta import relativedelta


st.set_page_config(page_title="Ticker Price Tracker", layout="wide")

MAX_TICKERS = 20

st.title("Ticker Price Tracker")
st.caption("한국 종목은 예: 삼성전자 005930.KS, 코스닥 247540.KQ 형태로 입력")


def parse_bulk_tickers(text: str) -> list[str]:
    if not text:
        return []

    raw = re.split(r"[\n\r\t,; ]+", text.strip())
    return [x.strip().upper() for x in raw if x.strip()][:MAX_TICKERS]


def init_ticker_state():
    for i in range(MAX_TICKERS):
        key = f"ticker_{i}"
        if key not in st.session_state:
            st.session_state[key] = ""


def apply_bulk_tickers():
    tickers = parse_bulk_tickers(st.session_state.get("bulk_input", ""))

    for i in range(MAX_TICKERS):
        st.session_state[f"ticker_{i}"] = tickers[i] if i < len(tickers) else ""


@st.cache_data(ttl=60 * 30)
def download_price_data(ticker: str, start: date, end: date) -> pd.DataFrame:
    df = yf.download(
        ticker,
        start=start,
        end=end,
        auto_adjust=True,
        progress=False,
        threads=False,
    )

    if df.empty:
        return pd.DataFrame()

    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)

    df = df.reset_index()
    df["Date"] = pd.to_datetime(df["Date"]).dt.date
    return df[["Date", "Close"]].dropna()


@st.cache_data(ttl=60 * 60)
def get_ticker_info(ticker: str) -> dict:
    try:
        info = yf.Ticker(ticker).info

        name = (
            info.get("longName")
            or info.get("shortName")
            or info.get("displayName")
            or ticker
        )

        currency = info.get("currency") or "-"

        return {
            "name": name,
            "currency": currency,
        }

    except Exception:
        return {
            "name": ticker,
            "currency": "-",
        }


def get_price_on_or_before(df: pd.DataFrame, target: date):
    available = df[df["Date"] <= target]

    if available.empty:
        return None, None

    row = available.iloc[-1]
    return row["Date"], float(row["Close"])


def calc_return(current, past):
    if current is None or past is None or past == 0:
        return None

    return current / past - 1


def fmt_price(value, currency):
    if value is None:
        return "-"

    if currency == "KRW":
        return f"₩{value:,.0f}"

    if currency == "USD":
        return f"${value:,.2f}"

    return f"{value:,.2f} {currency}"


def fmt_return(value):
    if value is None:
        return "-"

    sign = "+" if value > 0 else ""
    return f"{sign}{value:.2%}"


def render_stock_card(ticker: str, name: str, currency: str, price_info: dict):
    current_price = price_info["기준일"]["price"]
    current_date = price_info["기준일"]["date"]

    periods = ["1W", "1M", "3M", "6M", "12M", "3Y", "5Y"]

    with st.container(border=True):
        top_left, top_right = st.columns([1.7, 5])

        with top_left:
            st.caption(ticker)
            st.subheader(name)
            st.metric(
                label=f"기준일 가격 ({currency})",
                value=fmt_price(current_price, currency),
            )
            st.caption(f"실제 거래일: {current_date}")

        with top_right:
            cols = st.columns(7)

            for col, period in zip(cols, periods):
                data = price_info[period]

                with col:
                    st.metric(
                        label=period,
                        value=fmt_price(data["price"], currency),
                        delta=fmt_return(data["return"]),
                    )
                    st.caption(f"{data['date']}")


init_ticker_state()

base_date = st.date_input("기준일", value=date.today())

st.subheader("Bulk 입력")
st.text_area(
    "엑셀에서 티커를 복사해서 붙여넣기",
    key="bulk_input",
    height=100,
    placeholder="예: AAPL\nMSFT\n005930.KS\nBTC-USD",
)

st.button("Bulk 입력을 20개 칸에 채우기", on_click=apply_bulk_tickers)

st.subheader("티커 입력")

input_cols = st.columns(4)

for i in range(MAX_TICKERS):
    with input_cols[i % 4]:
        st.text_input(
            f"Ticker {i + 1}",
            key=f"ticker_{i}",
            placeholder="예: AAPL",
        )

tickers = [
    st.session_state[f"ticker_{i}"].strip().upper()
    for i in range(MAX_TICKERS)
    if st.session_state[f"ticker_{i}"].strip()
]

tickers = list(dict.fromkeys(tickers))

run = st.button("조회하기", type="primary")


if run:
    if not tickers:
        st.warning("티커를 1개 이상 입력하세요.")
        st.stop()

    start_date = base_date - relativedelta(years=5, months=2)
    end_date = base_date + timedelta(days=3)

    target_dates = {
        "기준일": base_date,
        "1W": base_date - timedelta(weeks=1),
        "1M": base_date - relativedelta(months=1),
        "3M": base_date - relativedelta(months=3),
        "6M": base_date - relativedelta(months=6),
        "12M": base_date - relativedelta(months=12),
        "3Y": base_date - relativedelta(years=3),
        "5Y": base_date - relativedelta(years=5),
    }

    st.subheader("조회 결과")

    for ticker in tickers:
        df = download_price_data(ticker, start_date, end_date)

        if df.empty:
            st.error(f"{ticker}: 데이터를 불러오지 못했습니다.")
            continue

        ticker_info = get_ticker_info(ticker)

        current_date, current_price = get_price_on_or_before(df, base_date)

        price_info = {}

        for label, target_date in target_dates.items():
            past_date, past_price = get_price_on_or_before(df, target_date)

            price_info[label] = {
                "date": past_date if past_date else "-",
                "price": past_price,
                "return": calc_return(current_price, past_price)
                if label != "기준일"
                else None,
            }

        render_stock_card(
            ticker=ticker,
            name=ticker_info["name"],
            currency=ticker_info["currency"],
            price_info=price_info,
        )

    st.info(
        "비거래일 기준일을 넣으면 해당일 이전의 가장 가까운 거래일 종가를 사용합니다. "
        "3Y/5Y 가격도 해당 시점 이전의 가장 가까운 거래일 종가 기준입니다."
    )