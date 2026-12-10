CREATE OR REPLACE PACKAGE BODY customer_rules AS

  FUNCTION calculate_discount(
    p_customer_id NUMBER,
    p_amount NUMBER
  ) RETURN NUMBER IS
    v_status VARCHAR2(20);
  BEGIN
    SELECT status
      INTO v_status
      FROM customers
     WHERE customer_id = p_customer_id;

    IF v_status = 'VIP' AND p_amount > 1000 THEN
      RETURN p_amount * 0.10;
    END IF;

    RETURN 0;
  END calculate_discount;

END customer_rules;
/
