; VC для функции copyKeeps: unsat = доказано, sat = контрпример
(set-option :produce-models true)
(set-logic ALL)
(define-fun tdiv ((a Int) (b Int)) Int (ite (>= a 0) (ite (>= b 0) (div a b) (- (div a (- b)))) (ite (>= b 0) (- (div (- a) b)) (div (- a) (- b)))))
(declare-const a (Array Int Int))
(declare-const a_len Int)
(assert (not (=> (and (> a_len 0) (>= a_len 0)) (and (and (= (select (store a 0 99) 0) 99) (= (select a 0) (select a 0))) (= (ite (> (+ 0 1) a_len) (+ 0 1) a_len) a_len)))))
(check-sat)
(get-model)
