; VC для функции growarray: unsat = доказано, sat = контрпример
(set-option :produce-models true)
(set-logic ALL)
(define-fun tdiv ((a Int) (b Int)) Int (ite (>= a 0) (ite (>= b 0) (div a b) (- (div a (- b)))) (ite (>= b 0) (- (div (- a) b)) (div (- a) (- b)))))
(assert (not (=> (and true) (and (and (and (and (= (ite (> (+ 3 1) (ite (> (+ 0 1) 0) (+ 0 1) 0)) (+ 3 1) (ite (> (+ 0 1) 0) (+ 0 1) 0)) 4) (= (select (store (store ((as const (Array Int Int)) 0) 0 42) 3 17) 0) 42)) (= (select (store (store ((as const (Array Int Int)) 0) 0 42) 3 17) 1) 0)) (= (select (store (store ((as const (Array Int Int)) 0) 0 42) 3 17) 2) 0)) (= (select (store (store ((as const (Array Int Int)) 0) 0 42) 3 17) 3) 17)))))
(check-sat)
(get-model)
