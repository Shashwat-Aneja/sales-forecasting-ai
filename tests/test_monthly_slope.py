import pandas as pd,pytest
from forecast import summarize_forecast

def test_slope_uses_actual_month_spacing_and_sales_units():
    history=pd.DataFrame({'month':[1,3,5],'sales':[10,20,30]})
    summary=summarize_forecast(history,35)
    assert summary['monthly_trend_slope']==pytest.approx(5)
