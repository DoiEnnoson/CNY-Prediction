# Method

## The idea

More than 200 Chinese companies are listed twice, in mainland China (A-shares) and in Hong Kong (H-shares). Both shares belong to the same company and carry the same dividend rights. Both markets are therefore judging the same businesses in the same economy, that of mainland China.

What differs is who is buying. In principle, shares on the mainland exchanges can be bought only by Chinese investors, while international investors are largely confined to Hong Kong. Since November 2014 the Stock Connect programme has opened a channel between the two markets, but only for selected shares and within daily quotas. The prices thus reflect the expectations of two different groups of investors. In most cases the Hong Kong share is cheaper.

In 2011 the economist Stefan Eichler showed that this discount contains an expectation about the yuan. The Hong Kong share is priced in Hong Kong dollars, which are tied to the US dollar. An investor who expects the yuan to fall will pay less for a company that earns its money in yuan. An investor who expects it to rise will pay more.

This project turns that idea into a daily forecast. It began as a reconstruction of Eichler's paper, which is documented in the [Eichler-Test](https://doiennoson.github.io/Eichler-Test/).

## How the prediction is calculated

**1. The discount.** For each company, both share prices are converted into US dollars.

    Discount = (H price / USDHKD) / (A price / USDCNY) - 1

A value of -0.30 means that the share costs 30 percent less in Hong Kong than on the mainland.

**2. The change over one year.** Today's discount is compared with the discount 364 days earlier, which is the same weekday. If there was no trading on that day, the last trading day before it counts, up to 28 days back.

**3. The average.** The prediction is based on the simple average of these changes across all companies, in percentage points. Large and small companies count the same. On 30 December 2026 it covered 144 companies.

**4. The direction.** If Hong Kong shares have become more expensive relative to the mainland, this points to a stronger yuan one year later. If they have become cheaper, it points to a weaker yuan.

| Average change in points | Compass |
|---|---|
| above +5 | Much stronger |
| +1 to +5 | Stronger |
| -1 to +1 | Neutral |
| -5 to -1 | Weaker |
| below -5 | Much weaker |

"Much weaker" means that the discount has moved a long way. It does not mean that the yuan will. The model gives a direction and no price target.

## Which companies are included

The prediction uses the companies with both listings that were not part of Eichler's original sample ([full list of companies](https://github.com/DoiEnnoson/CNY-Prediction/blob/main/config/companies.csv)). His 17 companies are calculated separately. That keeps the test honest, because the rule was found with one group of companies and checked with another. A newly listed company is left out for its first 84 days, when prices are often erratic.

## What is stored every day

On each day when both stock markets are open, prices are collected after the close, at 20:03 Beijing time. The discounts, the exchange rates and the prediction are then stored and are not changed afterwards. A day counts only if prices from both exchanges and both exchange rates are available. If fewer than 80 percent of the usual companies can be calculated, nothing is stored.

Live forecasts start on 4 January 2027. Everything before that date was calculated in hindsight, with the same formula. Where the data come from is listed at the end of this page.

## How good has it been?

The rules were fixed in writing before the method was tested on the new companies. The test used weekly data and asked one question, namely whether the yuan moved in the predicted direction over the following year.

| Period | Direction correct |
|---|---|
| 2016 to mid-2017 | 76% |
| mid-2017 to end of 2021 | 33% |
| since 2022 | 78% |

Since 2022, always predicting the same direction would have been right 57 percent of the time. The track record at the top of this page uses daily data since 2022 and therefore differs slightly.

Between mid-2017 and 2021 the method was wrong more often than right. In the daily data, not a single prediction from 2020 was correct. The reason is not known. Anyone using the predictions should assume that such a phase can return.

There is a second limit. Each forecast covers a full year, so neighbouring days share almost the same year. The results since 2022 rest on about four independent years, however many days are counted. That is enough to say that the idea has not been refuted. It is not enough to call it proven, and the track record should not be read as a probability.

## The adjusted line

When the yuan rises and share prices stay where they are, the discount still changes. Converted into dollars, the mainland share has become more expensive and the Hong Kong share has not. Part of the prediction is therefore only an echo of what the exchange rate has already done.

The adjusted line in the chart removes this part. It calculates today's discount with last year's exchange rates, so that only the movement of the share prices remains. On 30 December 2026 this changed the average from -8.2 to -4.7 points.

Neither version is the correct one. If Hong Kong does not follow a rising yuan, this may be a mere calculation effect, or it may show that investors doubt the rise. Both values are stored every day so that they can be compared. The compass always shows the unadjusted prediction.

Two further explanations were tested, US interest rates and the central bank's daily fixing. Neither explained the four-week changes in the discount reliably, so neither is used.

## Sectors and market orientation

The chart can also show single sectors, or companies grouped by their share of revenue from abroad. These views show which companies drive the prediction. They do not change it. The grouping by foreign revenue is based on recent annual reports and is applied to all earlier years.

## Sources and data

**Paper:** Stefan Eichler (2011): [Exchange rate expectations and the pricing of Chinese cross-listed stocks](https://econpapers.repec.org/RePEc:eee:jbfina:v:35:y:2011:i:2:p:443-455). *Journal of Banking & Finance* 35(2), 443-455.

**Code and data:** [CNY-Prediction on GitHub](https://github.com/DoiEnnoson/CNY-Prediction). The [data folder](https://github.com/DoiEnnoson/CNY-Prediction/tree/main/data) contains the daily discounts of all companies, the exchange rates and every prediction. The reconstruction of the paper is in [Eichler-Test](https://github.com/DoiEnnoson/Eichler-Test).

**Origin of the raw data:** share prices and live exchange rates from Yahoo Finance, historical exchange rates from the Federal Reserve ([yuan](https://fred.stlouisfed.org/series/DEXCHUS), [Hong Kong dollar](https://fred.stlouisfed.org/series/DEXHKUS)), company data from cninfo. The share prices themselves are not republished.

This project is independent research and not investment advice.
