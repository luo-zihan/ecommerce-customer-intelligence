-- F. Raw score distribution and text coverage (counts only; no review text is output)
SELECT
  COUNT(*) AS total_reviews,
  SUM(review_score = '1') AS score_1, SUM(review_score = '2') AS score_2,
  SUM(review_score = '3') AS score_3, SUM(review_score = '4') AS score_4,
  SUM(review_score = '5') AS score_5,
  SUM(review_score NOT IN ('1','2','3','4','5')) AS score_other,
  SUM(review_comment_message <> '') AS message_present,
  SUM(TRIM(review_comment_message, ' ' || char(9,10,13)) <> '') AS message_present_nonblank,
  SUM(review_comment_title <> '') AS title_present,
  SUM(TRIM(review_comment_title, ' ' || char(9,10,13)) <> '') AS title_present_nonblank,
  SUM(review_comment_title <> '' OR review_comment_message <> '') AS title_or_message_present,
  SUM(TRIM(review_comment_title, ' ' || char(9,10,13)) <> '' OR TRIM(review_comment_message, ' ' || char(9,10,13)) <> '') AS title_or_message_present_nonblank
FROM raw_order_reviews;
