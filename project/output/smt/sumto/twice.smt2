; VC для функции twice: unsat = доказано, sat = контрпример
(set-option :produce-models true)
(set-logic ALL)
(define-fun tdiv ((a Int) (b Int)) Int (ite (>= a 0) (ite (>= b 0) (div a b) (- (div a (- b)))) (ite (>= b 0) (- (div (- a) b)) (div (- a) (- b)))))
(declare-const x Int)
(assert (not (=> (and true) (= (+ x x) (* 2 x)))))
(check-sat)
(get-model)
